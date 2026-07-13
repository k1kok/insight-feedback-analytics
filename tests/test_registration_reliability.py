import os
import sys
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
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
from services import email_service  # noqa: E402


EMPRESA = {
    "id": "11111111-1111-1111-1111-111111111111",
    "nome": "Empresa Teste",
    "cnpj": "12345678000199",
    "token_cadastro": "TOKEN-CORRETO",
    "status": "ativa",
}
DADOS = {
    "nome": "Pessoa Teste",
    "email": "pessoa@example.com",
    "senha": "SenhaSegura123!",
    "cargo": "Atendente",
    "cnpj": "12345678000199",
    "token": "TOKEN-CORRETO",
}


def payload():
    return main.CadastroPayload(**DADOS)


def payload_confirmacao(codigo="123456"):
    return main.ConfirmarCadastroPayload(**DADOS, codigo=codigo)


def registro_codigo(**alteracoes):
    dados = {
        "id": "codigo-1",
        "codigo_hash": "hash-correto",
        "criado_em": datetime.now(timezone.utc).isoformat(),
        "expira_em": (datetime.now(timezone.utc) + timedelta(minutes=15)).isoformat(),
        "usado": False,
    }
    dados.update(alteracoes)
    return dados


class CadastroConfiabilidadeTests(unittest.TestCase):
    def test_solicitacao_completa_so_retorna_sucesso_apos_email(self):
        with (
            patch.object(main, "validar_dados_cadastro", return_value=(DADOS, EMPRESA)),
            patch.object(main, "exigir_supabase_admin", return_value=object()),
            patch.object(main, "emitir_codigo_cadastro", return_value="smtp") as emitir,
        ):
            resposta = main.solicitar_cadastro(payload())
        emitir.assert_called_once_with(DADOS)
        self.assertEqual(resposta["modo_envio"], "smtp")
        self.assertTrue(resposta["requer_confirmacao_email"])

    def test_falha_ao_salvar_codigo_nao_chama_smtp(self):
        with (
            patch.object(main, "validar_limite_codigo"),
            patch.object(
                main,
                "salvar_codigo_cadastro",
                side_effect=HTTPException(status_code=500, detail="falha controlada"),
            ),
            patch.object(main, "enviar_codigo_email") as enviar,
        ):
            with self.assertRaises(HTTPException):
                main.emitir_codigo_cadastro(DADOS)
        enviar.assert_not_called()

    def test_falha_smtp_cancela_codigo_novo_e_preserva_anteriores(self):
        with (
            patch.object(main, "validar_limite_codigo"),
            patch.object(main, "gerar_codigo_cadastro", return_value="654321"),
            patch.object(main, "salvar_codigo_cadastro", return_value={"id": "novo"}),
            patch.object(
                main,
                "enviar_codigo_email",
                side_effect=HTTPException(status_code=502, detail="SMTP indisponivel"),
            ),
            patch.object(main, "marcar_codigo_usado") as cancelar,
            patch.object(main, "invalidar_codigos_anteriores") as invalidar,
        ):
            with self.assertRaises(HTTPException) as contexto:
                main.emitir_codigo_cadastro(DADOS)
        self.assertEqual(contexto.exception.status_code, 502)
        cancelar.assert_called_once_with("novo")
        invalidar.assert_not_called()

    def test_smtp_aceito_ativa_novo_e_invalida_codigos_antigos(self):
        with (
            patch.object(main, "validar_limite_codigo"),
            patch.object(main, "gerar_codigo_cadastro", return_value="654321"),
            patch.object(main, "salvar_codigo_cadastro", return_value={"id": "novo"}),
            patch.object(main, "enviar_codigo_email", return_value="smtp") as enviar,
            patch.object(main, "invalidar_codigos_anteriores") as invalidar,
        ):
            modo = main.emitir_codigo_cadastro(DADOS)
        self.assertEqual(modo, "smtp")
        enviar.assert_called_once_with(
            DADOS["email"],
            "654321",
            idempotency_key="novo",
        )
        invalidar.assert_called_once_with(DADOS["email"], "novo")

    def test_reenvio_usa_mesmo_fluxo_seguro(self):
        with (
            patch.object(main, "validar_dados_cadastro", return_value=(DADOS, EMPRESA)),
            patch.object(main, "exigir_supabase_admin", return_value=object()),
            patch.object(main, "emitir_codigo_cadastro", return_value="smtp") as emitir,
        ):
            resposta = main.reenviar_codigo_cadastro(payload())
        self.assertEqual(resposta["mensagem"], "Codigo enviado para o e-mail informado.")
        emitir.assert_called_once_with(DADOS)

    def test_intervalo_minimo_de_reenvio(self):
        recente = {"criado_em": datetime.now(timezone.utc).isoformat()}
        with patch.object(main, "buscar_tentativas_codigo_recentes", return_value=[recente]):
            with self.assertRaises(HTTPException) as contexto:
                main.validar_limite_codigo(DADOS["email"])
        self.assertEqual(contexto.exception.status_code, 429)
        self.assertIn("segundos", contexto.exception.detail)

    def test_limite_de_reenvios(self):
        antigos = [
            {
                "criado_em": (
                    datetime.now(timezone.utc)
                    - timedelta(seconds=main.CADASTRO_REENVIO_INTERVALO_SEGUNDOS + 5)
                ).isoformat()
            }
            for _ in range(main.CADASTRO_REENVIO_LIMITE)
        ]
        with patch.object(main, "buscar_tentativas_codigo_recentes", return_value=antigos):
            with self.assertRaises(HTTPException) as contexto:
                main.validar_limite_codigo(DADOS["email"])
        self.assertEqual(contexto.exception.status_code, 429)
        self.assertIn("Limite", contexto.exception.detail)

    def test_falha_supabase_auth_interrompe_confirmacao(self):
        registro = registro_codigo()
        with (
            patch.object(main, "validar_dados_cadastro", return_value=(DADOS, EMPRESA)),
            patch.object(main, "buscar_codigos_confirmacao", return_value=[registro]),
            patch.object(main, "hash_codigo", return_value="hash-correto"),
            patch.object(main, "buscar_funcionario", return_value=None),
            patch.object(
                main,
                "preparar_usuario_auth_cadastro",
                side_effect=HTTPException(status_code=502, detail="Auth indisponivel"),
            ),
            patch.object(main, "criar_registro_funcionario") as inserir,
        ):
            with self.assertRaises(HTTPException) as contexto:
                main.confirmar_cadastro(payload_confirmacao())
        self.assertEqual(contexto.exception.status_code, 502)
        inserir.assert_not_called()

    def test_usuario_orfao_e_recuperado_no_auth(self):
        usuario = SimpleNamespace(id="usuario-orfao", email=DADOS["email"])
        admin = Mock()
        admin.update_user_by_id.return_value = SimpleNamespace(user=usuario)
        cliente = Mock()
        cliente.auth.admin = admin
        with (
            patch.object(
                main,
                "criar_usuario_confirmado",
                side_effect=HTTPException(status_code=409, detail="ja possui uma conta"),
            ),
            patch.object(main, "buscar_usuario_auth_por_email", return_value=usuario),
            patch.object(main, "exigir_supabase_admin", return_value=cliente),
        ):
            resultado, criado = main.preparar_usuario_auth_cadastro(DADOS, EMPRESA)
        self.assertIs(resultado, usuario)
        self.assertFalse(criado)
        atributos = admin.update_user_by_id.call_args.args[1]
        self.assertEqual(atributos["app_metadata"]["empresa_id"], EMPRESA["id"])

    def test_insert_idempotente_nao_remove_usuario_auth_existente(self):
        usuario = SimpleNamespace(id="usuario-1")
        funcionario = {
            "id": "usuario-1",
            "empresa_id": EMPRESA["id"],
            "nome": DADOS["nome"],
            "email": DADOS["email"],
        }
        cliente = Mock()
        cliente.table.return_value.insert.return_value.execute.side_effect = RuntimeError(
            "unique violation"
        )
        with (
            patch.object(main, "exigir_supabase_admin", return_value=cliente),
            patch.object(main, "buscar_funcionario", return_value=funcionario),
        ):
            salvo = main.criar_registro_funcionario(
                usuario,
                funcionario,
                remover_auth_em_falha=False,
            )
        self.assertEqual(salvo, funcionario)
        cliente.auth.admin.delete_user.assert_not_called()

    def test_codigo_ja_utilizado_e_rejeitado(self):
        registro = registro_codigo(usado=True)
        with (
            patch.object(main, "validar_dados_cadastro", return_value=(DADOS, EMPRESA)),
            patch.object(main, "buscar_codigos_confirmacao", return_value=[registro]),
            patch.object(main, "hash_codigo", return_value="hash-correto"),
        ):
            with self.assertRaises(HTTPException) as contexto:
                main.confirmar_cadastro(payload_confirmacao())
        self.assertEqual(contexto.exception.status_code, 409)
        self.assertIn("utilizado", contexto.exception.detail)

    def test_falha_ao_marcar_codigo_permite_recuperacao_na_tentativa_seguinte(self):
        registro = registro_codigo()
        funcionario = {
            "id": "usuario-1",
            "empresa_id": EMPRESA["id"],
            "nome": DADOS["nome"],
            "email": DADOS["email"],
        }
        with (
            patch.object(main, "validar_dados_cadastro", return_value=(DADOS, EMPRESA)),
            patch.object(main, "buscar_codigos_confirmacao", return_value=[registro]),
            patch.object(main, "hash_codigo", return_value="hash-correto"),
            patch.object(main, "buscar_funcionario", return_value=funcionario),
            patch.object(main, "marcar_codigo_usado", side_effect=RuntimeError("falha")),
        ):
            with self.assertRaises(HTTPException) as contexto:
                main.confirmar_cadastro(payload_confirmacao())
        self.assertEqual(contexto.exception.status_code, 503)

    def test_requisicoes_simultaneas_do_mesmo_email_sao_serializadas(self):
        concorrencia = 0
        maxima = 0

        def etapa_protegida():
            nonlocal concorrencia, maxima
            with main.bloquear_cadastro(DADOS["email"]):
                concorrencia += 1
                maxima = max(maxima, concorrencia)
                time.sleep(0.02)
                concorrencia -= 1

        with ThreadPoolExecutor(max_workers=2) as executor:
            list(executor.map(lambda _item: etapa_protegida(), range(2)))
        self.assertEqual(maxima, 1)

    def test_logs_nao_expoem_senha_token_codigo_ou_email_completo(self):
        saida = StringIO()
        with (
            patch.object(main, "validar_dados_cadastro", return_value=(DADOS, EMPRESA)),
            patch.object(main, "exigir_supabase_admin", return_value=object()),
            patch.object(main, "emitir_codigo_cadastro", return_value="smtp"),
            redirect_stdout(saida),
        ):
            main.solicitar_cadastro(payload())
        logs = saida.getvalue()
        for segredo in (DADOS["senha"], DADOS["token"], "123456", DADOS["email"]):
            self.assertNotIn(segredo, logs)
        self.assertIn("p***@example.com", logs)


class EmailServiceTests(unittest.TestCase):
    def setUp(self):
        self.ambiente = patch.dict(
            os.environ,
            {
                "SMTP_HOST": "smtp-relay.brevo.com",
                "SMTP_PORT": "587",
                "SMTP_USER": "usuario-smtp-teste",
                "SMTP_PASSWORD": "senha-smtp-nao-real",
                "SMTP_FROM": "remetente@example.com",
                "SMTP_FROM_NAME": "InSight",
                "SMTP_TIMEOUT_SEGUNDOS": "10",
                "EMAIL_TRANSPORT": "smtp",
                "BREVO_API_KEY": "",
                "CADASTRO_CODIGO_MINUTOS": "15",
            },
        )
        self.ambiente.start()

    def tearDown(self):
        self.ambiente.stop()

    def test_smtp_aceita_mensagem_texto_e_html_com_timeout(self):
        servidor = Mock()
        servidor.send_message.return_value = {}
        contexto = Mock()
        contexto.__enter__ = Mock(return_value=servidor)
        contexto.__exit__ = Mock(return_value=False)
        saida = StringIO()
        with patch.object(email_service.smtplib, "SMTP", return_value=contexto) as smtp:
            with redirect_stdout(saida):
                email_service.enviar_codigo_confirmacao("pessoa@example.com", "123456")
        self.assertEqual(smtp.call_args.kwargs["timeout"], 10.0)
        servidor.starttls.assert_called_once()
        servidor.login.assert_called_once()
        mensagem = servidor.send_message.call_args.args[0]
        self.assertTrue(mensagem.is_multipart())
        self.assertIn("text/plain", str(mensagem))
        self.assertIn("text/html", str(mensagem))
        self.assertIn("aceito_pelo_servidor", saida.getvalue())

    def test_timeout_smtp_retorna_erro_controlado(self):
        with patch.object(email_service.smtplib, "SMTP", side_effect=TimeoutError()):
            with self.assertRaises(email_service.SMTPEnvioError):
                email_service.enviar_codigo_confirmacao("pessoa@example.com", "123456")

    def test_destinatario_recusado_nao_e_considerado_sucesso(self):
        servidor = Mock()
        servidor.send_message.return_value = {"pessoa@example.com": (550, b"rejected")}
        contexto = Mock()
        contexto.__enter__ = Mock(return_value=servidor)
        contexto.__exit__ = Mock(return_value=False)
        with patch.object(email_service.smtplib, "SMTP", return_value=contexto):
            with self.assertRaises(email_service.SMTPEnvioError):
                email_service.enviar_codigo_confirmacao("pessoa@example.com", "123456")

    def test_logs_smtp_nao_expoem_codigo_ou_credenciais(self):
        servidor = Mock()
        servidor.send_message.return_value = {}
        contexto = Mock()
        contexto.__enter__ = Mock(return_value=servidor)
        contexto.__exit__ = Mock(return_value=False)
        saida = StringIO()
        with patch.object(email_service.smtplib, "SMTP", return_value=contexto):
            with redirect_stdout(saida):
                email_service.enviar_codigo_confirmacao("pessoa@example.com", "654321")
        logs = saida.getvalue()
        for segredo in ("654321", "senha-smtp-nao-real", "usuario-smtp-teste", "pessoa@example.com"):
            self.assertNotIn(segredo, logs)
        self.assertIn("p***@example.com", logs)

    def test_api_https_brevo_aceita_e_confirma_message_id(self):
        resposta = Mock(status_code=201)
        resposta.json.return_value = {"messageId": "id-nao-sensivel"}
        saida = StringIO()
        with (
            patch.dict(
                os.environ,
                {
                    "EMAIL_TRANSPORT": "brevo_api",
                    "BREVO_API_KEY": "chave-api-nao-real",
                },
            ),
            patch.object(email_service.httpx, "post", return_value=resposta) as post,
            redirect_stdout(saida),
        ):
            modo = email_service.enviar_codigo_confirmacao(
                "pessoa@example.com",
                "123456",
                idempotency_key="11111111-1111-1111-1111-111111111111",
            )
        self.assertEqual(modo, "brevo_api")
        self.assertEqual(post.call_args.args[0], email_service.BREVO_API_URL)
        self.assertEqual(post.call_args.kwargs["timeout"], 10.0)
        self.assertEqual(
            post.call_args.kwargs["json"]["headers"]["Idempotency-Key"],
            "11111111-1111-1111-1111-111111111111",
        )
        self.assertIn("htmlContent", post.call_args.kwargs["json"])
        self.assertIn("textContent", post.call_args.kwargs["json"])
        self.assertNotIn("chave-api-nao-real", saida.getvalue())
        self.assertNotIn("123456", saida.getvalue())
        self.assertNotIn("pessoa@example.com", saida.getvalue())

    def test_api_brevo_timeout_retorna_erro_controlado(self):
        with (
            patch.dict(
                os.environ,
                {
                    "EMAIL_TRANSPORT": "brevo_api",
                    "BREVO_API_KEY": "chave-api-nao-real",
                },
            ),
            patch.object(
                email_service.httpx,
                "post",
                side_effect=httpx_timeout(),
            ),
        ):
            with self.assertRaises(email_service.SMTPEnvioError):
                email_service.enviar_codigo_confirmacao(
                    "pessoa@example.com",
                    "123456",
                )


def httpx_timeout():
    requisicao = email_service.httpx.Request("POST", email_service.BREVO_API_URL)
    return email_service.httpx.ReadTimeout("timeout", request=requisicao)


if __name__ == "__main__":
    unittest.main()
