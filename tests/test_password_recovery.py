import io
import json
import subprocess
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from fastapi import HTTPException


PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
FRONTEND = PROJECT_ROOT / "frontend"
DEPLOY_FRONTEND = PROJECT_ROOT / "deploy" / "frontend"
RECOVERY_JS = FRONTEND / "js" / "password-recovery.js"
sys.path.insert(0, str(BACKEND_DIR))

import main  # noqa: E402


TOKEN_ACESSO_TESTE = "cabecalho.payload.assinatura-recuperacao"
TOKEN_REFRESH_TESTE = "refresh-recuperacao-nao-real"
SENHA_NOVA_TESTE = "NovaSenhaSegura123!"


def cliente_auth(auth):
    return SimpleNamespace(auth=auth)


def executar_node(codigo: str) -> str:
    resultado = subprocess.run(
        ["node", "-e", codigo],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return resultado.stdout.strip()


def carregar_funcoes_recuperacao(expressao: str) -> dict:
    arquivo = json.dumps(str(RECOVERY_JS))
    codigo = f'''
      const fs = require("fs"), vm = require("vm");
      const contexto = {{
        URLSearchParams,
        document: {{ readyState: "loading", addEventListener: () => {{}} }},
        setTimeout, clearTimeout
      }};
      contexto.window = contexto;
      vm.createContext(contexto);
      vm.runInContext(fs.readFileSync({arquivo}, "utf8"), contexto);
      console.log(JSON.stringify({expressao}));
    '''
    return json.loads(executar_node(codigo))


class PasswordRecoveryBackendTests(unittest.TestCase):
    def test_email_invalido_e_rejeitado_antes_do_supabase(self):
        with patch.object(main, "criar_cliente_auth") as criar:
            with self.assertRaises(HTTPException) as contexto:
                main.solicitar_recuperacao_senha(
                    main.SolicitarRecuperacaoSenhaPayload(email="email-invalido")
                )
        self.assertEqual(contexto.exception.status_code, 400)
        criar.assert_not_called()

    def test_envio_valido_usa_recuperacao_oficial_e_redirect_publico(self):
        reset = Mock(return_value=None)
        auth = SimpleNamespace(reset_password_email=reset)
        with patch.object(main, "criar_cliente_auth", return_value=cliente_auth(auth)):
            resposta = main.solicitar_recuperacao_senha(
                main.SolicitarRecuperacaoSenhaPayload(email="Pessoa@Example.com")
            )

        reset.assert_called_once_with(
            "pessoa@example.com",
            {"redirect_to": "https://1nsight.netlify.app/redefinir-senha.html"},
        )
        self.assertEqual(resposta["mensagem"], main.MENSAGEM_RECUPERACAO_NEUTRA)

    def test_email_inexistente_recebe_a_mesma_mensagem_neutra(self):
        reset = Mock(side_effect=RuntimeError("User not found"))
        auth = SimpleNamespace(reset_password_email=reset)
        with patch.object(main, "criar_cliente_auth", return_value=cliente_auth(auth)):
            resposta = main.solicitar_recuperacao_senha(
                main.SolicitarRecuperacaoSenhaPayload(email="naoexiste@example.com")
            )
        self.assertEqual(resposta["mensagem"], main.MENSAGEM_RECUPERACAO_NEUTRA)

    def test_senha_curta_e_confirmacao_diferente_sao_rejeitadas(self):
        casos = [
            ("curta", "curta", "pelo menos 8"),
            (SENHA_NOVA_TESTE, "OutraSenha123!", "nao coincidem"),
        ]
        for senha, confirmacao, trecho in casos:
            with self.subTest(trecho=trecho):
                with patch.object(main, "criar_cliente_auth") as criar:
                    with self.assertRaises(HTTPException) as contexto:
                        main.redefinir_senha(main.RedefinirSenhaPayload(
                            nova_senha=senha,
                            confirmar_senha=confirmacao,
                            access_token=TOKEN_ACESSO_TESTE,
                            refresh_token=TOKEN_REFRESH_TESTE,
                            tipo="recovery",
                        ))
                self.assertIn(trecho, contexto.exception.detail)
                criar.assert_not_called()

    def test_sessao_de_recuperacao_ausente_e_rejeitada(self):
        with patch.object(main, "criar_cliente_auth") as criar:
            with self.assertRaises(HTTPException) as contexto:
                main.redefinir_senha(main.RedefinirSenhaPayload(
                    nova_senha=SENHA_NOVA_TESTE,
                    confirmar_senha=SENHA_NOVA_TESTE,
                ))
        self.assertIn("Sessao de recuperacao ausente", contexto.exception.detail)
        criar.assert_not_called()

    def test_link_expirado_retorna_mensagem_clara(self):
        auth = SimpleNamespace(
            set_session=Mock(side_effect=RuntimeError("Refresh token expired")),
            update_user=Mock(),
            sign_out=Mock(),
        )
        with patch.object(main, "criar_cliente_auth", return_value=cliente_auth(auth)):
            with self.assertRaises(HTTPException) as contexto:
                main.redefinir_senha(main.RedefinirSenhaPayload(
                    nova_senha=SENHA_NOVA_TESTE,
                    confirmar_senha=SENHA_NOVA_TESTE,
                    access_token=TOKEN_ACESSO_TESTE,
                    refresh_token=TOKEN_REFRESH_TESTE,
                    tipo="recovery",
                ))
        self.assertIn("invalido ou expirou", contexto.exception.detail)
        auth.update_user.assert_not_called()
        auth.sign_out.assert_not_called()

    def test_senha_igual_a_anterior_preserva_erro_do_provedor(self):
        auth = SimpleNamespace(
            set_session=Mock(return_value=SimpleNamespace(user=object(), session=object())),
            update_user=Mock(side_effect=RuntimeError("New password should be different from the old password")),
            sign_out=Mock(),
        )
        with patch.object(main, "criar_cliente_auth", return_value=cliente_auth(auth)):
            with self.assertRaises(HTTPException) as contexto:
                main.redefinir_senha(main.RedefinirSenhaPayload(
                    nova_senha=SENHA_NOVA_TESTE,
                    confirmar_senha=SENHA_NOVA_TESTE,
                    access_token=TOKEN_ACESSO_TESTE,
                    refresh_token=TOKEN_REFRESH_TESTE,
                    tipo="recovery",
                ))
        self.assertIn("diferente da senha anterior", contexto.exception.detail)
        auth.sign_out.assert_called_once_with()

    def test_redefinicao_bem_sucedida_atualiza_e_encerra_sessao_temporaria(self):
        auth = SimpleNamespace(
            set_session=Mock(return_value=SimpleNamespace(user=object(), session=object())),
            update_user=Mock(return_value=SimpleNamespace(user=object())),
            sign_out=Mock(),
        )
        saida = io.StringIO()
        with (
            patch.object(main, "criar_cliente_auth", return_value=cliente_auth(auth)),
            redirect_stdout(saida),
        ):
            resposta = main.redefinir_senha(main.RedefinirSenhaPayload(
                nova_senha=SENHA_NOVA_TESTE,
                confirmar_senha=SENHA_NOVA_TESTE,
                access_token=TOKEN_ACESSO_TESTE,
                refresh_token=TOKEN_REFRESH_TESTE,
                tipo="recovery",
            ))

        auth.set_session.assert_called_once_with(TOKEN_ACESSO_TESTE, TOKEN_REFRESH_TESTE)
        auth.update_user.assert_called_once_with({"password": SENHA_NOVA_TESTE})
        auth.sign_out.assert_called_once_with()
        self.assertIn("Senha atualizada com sucesso", resposta["mensagem"])
        self.assertTrue(resposta["redirecionar_para"].endswith("index.html#login"))
        logs = saida.getvalue()
        self.assertNotIn(SENHA_NOVA_TESTE, logs)
        self.assertNotIn(TOKEN_ACESSO_TESTE, logs)
        self.assertNotIn(TOKEN_REFRESH_TESTE, logs)


class PasswordRecoveryFrontendTests(unittest.TestCase):
    def test_botao_do_login_abre_interface_de_recuperacao(self):
        html = (FRONTEND / "index.html").read_text(encoding="utf-8")
        self.assertIn('href="redefinir-senha.html?solicitar=1" class="forgot-link"', html)
        self.assertNotIn("Recuperacao de senha depende do backend", html)

    def test_pagina_tem_campos_acessiveis_e_retorno_ao_login(self):
        html = (FRONTEND / "redefinir-senha.html").read_text(encoding="utf-8")
        for trecho in (
            'for="recoveryEmail"',
            'for="newPassword"',
            'for="confirmPassword"',
            'id="resetPasswordBtn"',
            'data-password-target="newPassword"',
            'data-password-target="confirmPassword"',
            'role="status"',
            'aria-live="polite"',
            'href="index.html#login"',
        ):
            self.assertIn(trecho, html)

    def test_validacao_frontend_de_email_senha_curta_e_senhas_diferentes(self):
        dados = carregar_funcoes_recuperacao('({\n'
            '  emailInvalido: contexto.PasswordRecovery.emailValidoRecuperacao("invalido"),\n'
            '  emailValido: contexto.PasswordRecovery.emailValidoRecuperacao("pessoa@example.com"),\n'
            '  curta: contexto.PasswordRecovery.validarNovasSenhas("1234567", "1234567"),\n'
            '  diferentes: contexto.PasswordRecovery.validarNovasSenhas("12345678", "87654321")\n'
            '})')
        self.assertFalse(dados["emailInvalido"])
        self.assertTrue(dados["emailValido"])
        self.assertIn("8 caracteres", dados["curta"]["mensagem"])
        self.assertIn("não coincidem", dados["diferentes"]["mensagem"])

    def test_link_valido_expirado_e_token_ausente(self):
        dados = carregar_funcoes_recuperacao('({\n'
            '  valido: contexto.PasswordRecovery.interpretarLinkRecuperacao({search:"", hash:"#access_token=abc&refresh_token=def&type=recovery"}),\n'
            '  expirado: contexto.PasswordRecovery.interpretarLinkRecuperacao({search:"", hash:"#error=access_denied&error_code=otp_expired"}),\n'
            '  ausente: contexto.PasswordRecovery.interpretarLinkRecuperacao({search:"", hash:""}),\n'
            '  solicitar: contexto.PasswordRecovery.interpretarLinkRecuperacao({search:"?solicitar=1", hash:""})\n'
            '})')
        self.assertEqual(dados["valido"]["modo"], "redefinir")
        self.assertEqual(dados["expirado"], {"modo": "erro", "motivo": "expirado"})
        self.assertEqual(dados["ausente"], {"modo": "erro", "motivo": "ausente"})
        self.assertEqual(dados["solicitar"]["modo"], "solicitar")

    def test_api_publica_nao_envia_sessao_local_no_cabecalho(self):
        arquivo = json.dumps(str(FRONTEND / "js" / "api.js"))
        codigo = f'''
          const fs = require("fs"), vm = require("vm");
          let opcoes = null;
          const contexto = {{
            API_BASE_URL: "https://api.example.test",
            API_CONFIG: {{ rotas: {{}}, timeoutMs: 1000 }},
            AppState: {{}},
            localStorage: {{ getItem: () => "sessao-que-nao-deve-ser-enviada", removeItem: () => {{}} }},
            URL, AbortController, setTimeout, clearTimeout,
            fetch: async (url, opts) => {{
              opcoes = opts;
              return {{ ok: true, status: 200, headers: {{ get: () => "application/json" }}, json: async () => ({{ mensagem: "ok" }}) }};
            }}
          }};
          contexto.window = contexto;
          vm.createContext(contexto);
          vm.runInContext(fs.readFileSync({arquivo}, "utf8"), contexto);
          contexto.solicitarRecuperacaoSenhaApi("pessoa@example.com").then(() => {{
            console.log(JSON.stringify(opcoes));
          }});
        '''
        opcoes = json.loads(executar_node(codigo))
        self.assertNotIn("Authorization", opcoes["headers"])
        self.assertEqual(json.loads(opcoes["body"]), {"email": "pessoa@example.com"})

    def test_tokens_nao_sao_persistidos_nem_registrados_no_frontend(self):
        js = RECOVERY_JS.read_text(encoding="utf-8")
        self.assertNotIn("localStorage", js)
        self.assertNotIn("sessionStorage", js)
        self.assertNotIn("console.log", js)
        self.assertIn("history", js)
        self.assertIn("replaceState", js)

    def test_frontend_e_pacote_netlify_estao_sincronizados(self):
        for relativo in (
            "index.html",
            "redefinir-senha.html",
            "_redirects",
            "css/password-recovery.css",
            "js/api.js",
            "js/password-recovery.js",
            "js/config.js",
        ):
            self.assertEqual(
                (FRONTEND / relativo).read_bytes(),
                (DEPLOY_FRONTEND / relativo).read_bytes(),
                relativo,
            )


if __name__ == "__main__":
    unittest.main()
