import sys
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from fastapi import HTTPException


PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
sys.path.insert(0, str(BACKEND_DIR))

import main  # noqa: E402


EMPRESA_ATIVA = {
    "id": "11111111-1111-1111-1111-111111111111",
    "nome": "Empresa Teste",
    "cnpj": "12345678000199",
    "token_cadastro": "TOKEN-CORRETO",
    "status": "ativa",
}


def payload_cadastro(**alteracoes):
    dados = {
        "nome": "Pessoa de Teste",
        "email": "teste@example.com",
        "senha": "senha-segura",
        "cargo": "Atendente",
        "cnpj": "12.345.678/0001-99",
        "token": "TOKEN-CORRETO",
    }
    dados.update(alteracoes)
    return main.CadastroPayload(**dados)


class Resposta:
    def __init__(self, data=None):
        self.data = data or []


class ConsultaFeedbacks:
    def __init__(self, dados):
        self.dados = dados
        self.filtros = []

    def select(self, _colunas):
        return self

    def eq(self, coluna, valor):
        self.filtros.append((coluna, valor))
        return self

    def order(self, _coluna, desc=False):
        return self

    def limit(self, _limite):
        return self

    def execute(self):
        empresa_id = dict(self.filtros).get("empresa_id")
        return Resposta([
            item for item in self.dados
            if item["empresa_id"] == empresa_id
        ])


class ClienteFeedbacks:
    def __init__(self, dados):
        self.consulta = ConsultaFeedbacks(dados)

    def table(self, tabela):
        assert tabela == "feedbacks"
        return self.consulta


class BackendTests(unittest.TestCase):
    def test_inicializacao_e_rotas_publicas(self):
        self.assertEqual(main.health(), {"ok": True, "porta": 8010})
        self.assertEqual(main.home()["status"], "Backend funcionando")

    def test_cnpj_inexistente(self):
        with (
            patch.object(main, "buscar_empresa_por_cnpj", return_value=None),
            patch.object(main, "buscar_funcionario", return_value=None),
        ):
            with self.assertRaises(HTTPException) as contexto:
                main.validar_dados_cadastro(payload_cadastro())
        self.assertEqual(contexto.exception.status_code, 400)

    def test_empresa_inativa(self):
        empresa = {**EMPRESA_ATIVA, "status": "inativa"}
        with (
            patch.object(main, "buscar_empresa_por_cnpj", return_value=empresa),
            patch.object(main, "buscar_funcionario", return_value=None),
        ):
            with self.assertRaises(HTTPException) as contexto:
                main.validar_dados_cadastro(payload_cadastro())
        self.assertEqual(contexto.exception.status_code, 403)

    def test_token_incorreto(self):
        with (
            patch.object(main, "buscar_empresa_por_cnpj", return_value=EMPRESA_ATIVA),
            patch.object(main, "buscar_funcionario", return_value=None),
        ):
            with self.assertRaises(HTTPException) as contexto:
                main.validar_dados_cadastro(payload_cadastro(token="TOKEN-ERRADO"))
        self.assertEqual(contexto.exception.status_code, 400)

    def test_email_ja_cadastrado_na_tabela_funcionarios(self):
        with (
            patch.object(main, "buscar_empresa_por_cnpj", return_value=EMPRESA_ATIVA),
            patch.object(main, "buscar_funcionario", return_value={"id": "existente"}),
        ):
            with self.assertRaises(HTTPException) as contexto:
                main.validar_dados_cadastro(payload_cadastro())
        self.assertEqual(contexto.exception.status_code, 409)

    def test_email_orfao_no_auth_pode_receber_codigo(self):
        dados = {"email": "teste@example.com"}
        with (
            patch.object(
                main,
                "validar_dados_cadastro",
                return_value=(dados, EMPRESA_ATIVA),
            ),
            patch.object(main, "exigir_supabase_admin", return_value=object()),
            patch.object(main, "emitir_codigo_cadastro", return_value="smtp") as emitir,
        ):
            resposta = main.solicitar_cadastro(payload_cadastro())
        self.assertTrue(resposta["requer_confirmacao_email"])
        emitir.assert_called_once_with(dados)

    def test_criacao_auth_usa_confirmacao_personalizada(self):
        user = SimpleNamespace(id="usuario-confirmado")
        admin_auth = Mock()
        admin_auth.create_user.return_value = SimpleNamespace(user=user)
        cliente = Mock()
        cliente.auth.admin = admin_auth
        dados = payload_cadastro().model_dump()

        with patch.object(main, "exigir_supabase_admin", return_value=cliente):
            resposta = main.criar_usuario_confirmado(dados, EMPRESA_ATIVA)

        atributos = admin_auth.create_user.call_args.args[0]
        self.assertIs(resposta, user)
        self.assertTrue(atributos["email_confirm"])
        self.assertEqual(
            atributos["app_metadata"]["empresa_id"],
            EMPRESA_ATIVA["id"],
        )
        self.assertNotIn("empresa_id", atributos["user_metadata"])

    def test_codigo_incorreto(self):
        payload = main.ConfirmarCadastroPayload(
            **payload_cadastro().model_dump(),
            codigo="000000",
        )
        registro = {
            "id": "codigo-1",
            "codigo_hash": "hash-correto",
            "expira_em": (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat(),
        }
        with (
            patch.object(
                main,
                "validar_dados_cadastro",
                return_value=({"email": "teste@example.com"}, EMPRESA_ATIVA),
            ),
            patch.object(main, "buscar_codigos_confirmacao", return_value=[registro]),
            patch.object(main, "hash_codigo", return_value="hash-incorreto"),
        ):
            with self.assertRaises(HTTPException) as contexto:
                main.confirmar_cadastro(payload)
        self.assertEqual(contexto.exception.status_code, 400)

    def test_codigo_expirado(self):
        payload = main.ConfirmarCadastroPayload(
            **payload_cadastro().model_dump(),
            codigo="123456",
        )
        registro = {
            "id": "codigo-1",
            "codigo_hash": "hash",
            "expira_em": (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(),
        }
        with (
            patch.object(
                main,
                "validar_dados_cadastro",
                return_value=({"email": "teste@example.com"}, EMPRESA_ATIVA),
            ),
            patch.object(main, "buscar_codigos_confirmacao", return_value=[registro]),
            patch.object(main, "hash_codigo", return_value="hash"),
        ):
            with self.assertRaises(HTTPException) as contexto:
                main.confirmar_cadastro(payload)
        self.assertEqual(contexto.exception.status_code, 400)

    def test_cadastro_valido_cria_auth_e_funcionario_vinculado(self):
        payload = main.ConfirmarCadastroPayload(
            **payload_cadastro().model_dump(),
            codigo="123456",
        )
        dados = payload_cadastro().model_dump()
        dados["email"] = dados["email"].lower()
        dados["cnpj"] = "12345678000199"
        registro = {
            "id": "codigo-1",
            "codigo_hash": "hash-correto",
            "expira_em": (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat(),
        }
        user = SimpleNamespace(id="22222222-2222-2222-2222-222222222222")
        funcionario = {
            "id": str(user.id),
            "empresa_id": EMPRESA_ATIVA["id"],
            "nome": dados["nome"],
            "email": dados["email"],
            "cargo": dados["cargo"],
        }
        with (
            patch.object(main, "validar_dados_cadastro", return_value=(dados, EMPRESA_ATIVA)),
            patch.object(main, "buscar_codigos_confirmacao", return_value=[registro]),
            patch.object(main, "hash_codigo", return_value="hash-correto"),
            patch.object(main, "buscar_funcionario", return_value=None),
            patch.object(main, "preparar_usuario_auth_cadastro", return_value=(user, True)),
            patch.object(
                main,
                "criar_registro_funcionario",
                return_value=funcionario,
            ) as criar_funcionario,
            patch.object(main, "marcar_codigo_usado") as marcar_usado,
        ):
            resposta = main.confirmar_cadastro(payload)

        self.assertEqual(resposta["funcionario"]["empresa_id"], EMPRESA_ATIVA["id"])
        criar_funcionario.assert_called_once()
        marcar_usado.assert_called_once_with("codigo-1")

    def test_falha_em_funcionario_remove_usuario_auth(self):
        admin_auth = Mock()
        admin_auth.delete_user.return_value = None
        cliente = Mock()
        cliente.auth.admin = admin_auth
        cliente.table.return_value.insert.return_value.execute.side_effect = RuntimeError(
            "falha de insert"
        )
        user = SimpleNamespace(id="33333333-3333-3333-3333-333333333333")

        with (
            patch.object(main, "exigir_supabase_admin", return_value=cliente),
            redirect_stdout(StringIO()),
        ):
            with self.assertRaises(HTTPException) as contexto:
                main.criar_registro_funcionario(user, {"id": str(user.id)})

        admin_auth.delete_user.assert_called_once_with(str(user.id))
        self.assertIn("removido automaticamente", contexto.exception.detail)

    def test_falha_de_rollback_nao_fica_silenciosa(self):
        admin_auth = Mock()
        admin_auth.delete_user.side_effect = RuntimeError("falha de rollback")
        cliente = Mock()
        cliente.auth.admin = admin_auth
        cliente.table.return_value.insert.return_value.execute.side_effect = RuntimeError(
            "falha de insert"
        )
        user = SimpleNamespace(id="44444444-4444-4444-4444-444444444444")

        with (
            patch.object(main, "exigir_supabase_admin", return_value=cliente),
            redirect_stdout(StringIO()),
        ):
            with self.assertRaises(HTTPException) as contexto:
                main.criar_registro_funcionario(user, {"id": str(user.id)})

        self.assertIn("Cadastro incompleto detectado", contexto.exception.detail)

    def test_login_com_senha_errada(self):
        cliente_auth = Mock()
        cliente_auth.auth.sign_in_with_password.side_effect = RuntimeError(
            "Invalid login credentials"
        )
        with patch.object(main, "criar_cliente_auth", return_value=cliente_auth):
            with self.assertRaises(HTTPException) as contexto:
                main.login(main.LoginPayload(email="teste@example.com", senha="errada"))
        self.assertEqual(contexto.exception.status_code, 401)

    def test_login_correto(self):
        user = SimpleNamespace(id="usuario-1", email="teste@example.com")
        session = SimpleNamespace(
            access_token="access",
            refresh_token="refresh",
            expires_at=123,
            token_type="bearer",
        )
        cliente_auth = Mock()
        cliente_auth.auth.sign_in_with_password.return_value = SimpleNamespace(
            user=user,
            session=session,
        )
        dados = {
            "funcionario": {"id": "usuario-1", "empresa_id": EMPRESA_ATIVA["id"]},
            "empresa": EMPRESA_ATIVA,
        }
        with (
            patch.object(main, "criar_cliente_auth", return_value=cliente_auth),
            patch.object(main, "montar_usuario_logado", return_value=dados),
        ):
            resposta = main.login(
                main.LoginPayload(email="teste@example.com", senha="senha-segura")
            )
        self.assertEqual(resposta["sessao"]["access_token"], "access")
        self.assertEqual(resposta["funcionario"]["empresa_id"], EMPRESA_ATIVA["id"])

    def test_feedbacks_sao_filtrados_pela_empresa_logada(self):
        dados = [
            {"id": "fb-a", "empresa_id": "empresa-a"},
            {"id": "fb-b", "empresa_id": "empresa-b"},
        ]
        cliente = ClienteFeedbacks(dados)
        usuario = {"funcionario": {"empresa_id": "empresa-a"}}
        with patch.object(main, "exigir_supabase", return_value=cliente):
            resposta = main.listar_feedbacks(dados=usuario)
        self.assertEqual(resposta, [{"id": "fb-a", "empresa_id": "empresa-a"}])
        self.assertIn(("empresa_id", "empresa-a"), cliente.consulta.filtros)

    def test_feedback_sem_empresa_e_rejeitado(self):
        with self.assertRaises(HTTPException) as contexto:
            main.inserir_feedback({"mensagem": "sem empresa"})
        self.assertEqual(contexto.exception.status_code, 500)


if __name__ == "__main__":
    unittest.main()
