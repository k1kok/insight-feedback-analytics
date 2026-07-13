import hashlib
import hmac
import io
import json
import os
import sys
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import Mock, patch

from fastapi import HTTPException
from fastapi.testclient import TestClient


PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
sys.path.insert(0, str(BACKEND_DIR))

import main  # noqa: E402
from services import gemini_service  # noqa: E402


def erro_http_meta(status, payload):
    corpo = io.BytesIO(json.dumps(payload).encode("utf-8"))
    return urllib.error.HTTPError(
        "https://graph.facebook.com/messages",
        status,
        "erro",
        {},
        corpo,
    )


def resposta_bloqueio_meta():
    return erro_http_meta(400, {
        "error": {
            "message": "Business Account locked",
            "code": 131031,
            "error_data": {"title": "Business Account locked"},
        }
    })


class WhatsAppSafetyTests(unittest.TestCase):
    def setUp(self):
        main.WHATSAPP_MESSAGE_IDS_EM_PROCESSAMENTO.clear()
        envio_respostas = patch.object(main, "WHATSAPP_SEND_RESPONSES", True)
        envio_respostas.start()
        self.addCleanup(envio_respostas.stop)

    def processar_feedback_com_cliente(self):
        cliente = {
            "id": "cliente-1",
            "nome": "Cliente Teste",
            "local_atendimento": "Unidade Centro",
        }
        feedback = {"id": "feedback-1", "mensagem": "Atendimento demorou muito"}
        sessao = {"etapa": "concluido", "dados_temp": {}}
        patches = (
            patch.object(main, "EMPRESA_ID_DEFAULT", "empresa-1"),
            patch.object(main, "buscar_feedback_por_id", return_value=None),
            patch.object(main, "mensagem_deve_ser_feedback", return_value=True),
            patch.object(main, "buscar_sessao_whatsapp", return_value=sessao),
            patch.object(main, "buscar_cliente_whatsapp", return_value=cliente),
            patch.object(main, "montar_feedback_com_ia", return_value=feedback),
            patch.object(main, "salvar_feedback_whatsapp", return_value=feedback),
            patch.object(main, "salvar_sessao_whatsapp"),
            patch.object(main, "registrar_envio_whatsapp", return_value=None),
        )
        for item in patches:
            item.start()
            self.addCleanup(item.stop)
        return main.processar_mensagem_whatsapp({
            "telefone": "5531999999999",
            "mensagem": "Atendimento demorou muito",
            "tipo": "texto",
            "whatsapp_message_id": "wamid.teste-seguranca",
        })

    def test_envio_desabilitado_nao_chama_meta(self):
        with (
            patch.object(main, "WHATSAPP_SEND_ENABLED", False),
            patch.object(main, "WHATSAPP_SEND_MODE", "meta"),
            patch.object(main, "resposta_json_http") as chamada_meta,
        ):
            resultado = main.enviar_mensagem_whatsapp("5531999999999", "Resposta")

        chamada_meta.assert_not_called()
        self.assertEqual(resultado["status"], "desabilitado")
        self.assertFalse(resultado["enviado"])

    def test_feedback_e_processado_com_envio_desabilitado(self):
        with (
            patch.object(main, "WHATSAPP_SEND_ENABLED", False),
            patch.object(main, "WHATSAPP_SEND_MODE", "meta"),
            patch.object(main, "WHATSAPP_AUTO_REPLY", True),
            patch.object(main, "resposta_json_http") as chamada_meta,
        ):
            resultado = self.processar_feedback_com_cliente()

        chamada_meta.assert_not_called()
        self.assertTrue(resultado["processado"])
        self.assertTrue(resultado["feedback_salvo"])
        self.assertEqual(resultado["envio_whatsapp"]["status"], "desabilitado")

    def test_codigo_131031_e_reconhecido_como_bloqueio_meta(self):
        with (
            patch.object(main, "WHATSAPP_SEND_ENABLED", True),
            patch.object(main, "WHATSAPP_SEND_MODE", "meta"),
            patch.object(main, "WHATSAPP_ACCESS_TOKEN", "token-falso-de-teste"),
            patch.object(main, "WHATSAPP_PHONE_NUMBER_ID", "phone-id-teste"),
            patch.object(main, "resposta_json_http", side_effect=resposta_bloqueio_meta()),
            patch.object(main, "registrar_envio_whatsapp", return_value=None),
        ):
            resultado = main.enviar_mensagem_whatsapp("5531999999999", "Resposta")

        self.assertEqual(resultado["status"], "bloqueado_meta")
        self.assertEqual(resultado["codigo"], "131031")
        self.assertFalse(resultado["enviado"])

    def test_bloqueio_meta_nao_apaga_feedback_processado(self):
        with (
            patch.object(main, "WHATSAPP_SEND_ENABLED", True),
            patch.object(main, "WHATSAPP_SEND_MODE", "meta"),
            patch.object(main, "WHATSAPP_AUTO_REPLY", True),
            patch.object(main, "WHATSAPP_ACCESS_TOKEN", "token-falso-de-teste"),
            patch.object(main, "WHATSAPP_PHONE_NUMBER_ID", "phone-id-teste"),
            patch.object(main, "resposta_json_http", side_effect=resposta_bloqueio_meta()),
        ):
            resultado = self.processar_feedback_com_cliente()

        self.assertTrue(resultado["feedback_salvo"])
        self.assertIsNotNone(resultado["feedback"])
        self.assertEqual(resultado["envio_whatsapp"]["status"], "bloqueado_meta")

    def test_timeout_meta_e_falha_temporaria(self):
        with (
            patch.object(main, "WHATSAPP_SEND_ENABLED", True),
            patch.object(main, "WHATSAPP_SEND_MODE", "meta"),
            patch.object(main, "WHATSAPP_ACCESS_TOKEN", "token-falso-de-teste"),
            patch.object(main, "WHATSAPP_PHONE_NUMBER_ID", "phone-id-teste"),
            patch.object(main, "resposta_json_http", side_effect=TimeoutError("timeout")),
            patch.object(main, "registrar_envio_whatsapp", return_value=None),
        ):
            resultado = main.enviar_mensagem_whatsapp("5531999999999", "Resposta")

        self.assertEqual(resultado["status"], "falha_temporaria")
        self.assertEqual(resultado["categoria"], "timeout_meta")
        self.assertTrue(resultado["temporario"])

    def test_status_http_meta_sao_classificados_sem_expor_corpo(self):
        esperados = {
            400: ("erro_desconhecido", "requisicao_rejeitada_meta"),
            401: ("erro_configuracao", "autenticacao_ou_permissao_meta"),
            403: ("erro_configuracao", "autenticacao_ou_permissao_meta"),
            429: ("falha_temporaria", "limite_meta"),
            500: ("falha_temporaria", "indisponibilidade_meta"),
            503: ("falha_temporaria", "indisponibilidade_meta"),
        }
        for status_http, (status, categoria) in esperados.items():
            with self.subTest(status_http=status_http):
                falha = main.classificar_falha_meta(
                    http_status=status_http,
                    corpo='{"error":{"message":"detalhe-sensivel"}}',
                )
                self.assertEqual(falha["status"], status)
                self.assertEqual(falha["categoria"], categoria)
                self.assertNotIn("detalhe-sensivel", falha["motivo"])

    def test_modo_demonstracao_nunca_chama_meta(self):
        with (
            patch.object(main, "WHATSAPP_SEND_ENABLED", True),
            patch.object(main, "WHATSAPP_SEND_MODE", "meta"),
            patch.object(main, "resposta_json_http") as chamada_meta,
            patch.object(main, "registrar_envio_whatsapp", return_value=None),
        ):
            resultado = main.enviar_mensagem_whatsapp(
                "5531999999999",
                "Resposta preparada",
                modo_demonstracao=True,
            )

        chamada_meta.assert_not_called()
        self.assertEqual(resultado["status"], "simulado")
        self.assertEqual(resultado["categoria"], "modo_demonstracao")
        self.assertFalse(resultado["enviado"])
        self.assertIsNone(resultado["resposta_meta"])

    def test_feedback_de_demonstracao_e_identificado(self):
        analise = {
            "sentimento": "neutro",
            "categoria": "outro",
            "urgencia": "baixa",
            "resumo": "Resumo",
            "resposta_sugerida": "Obrigado",
            "cliente_precisa_retorno": False,
            "ia_modelo": "mock-teste",
            "ia_processado_em": "2026-07-12T12:00:00+00:00",
            "ia_erro": None,
        }
        with patch.object(main, "analisar_feedback_ia", return_value=analise):
            feedback = main.montar_feedback_com_ia(
                empresa_id="empresa-1",
                telefone="5531999999999",
                mensagem="Feedback de demonstracao",
                tipo="texto",
                cliente=None,
                origem="demonstracao",
            )
        self.assertEqual(feedback["origem"], "demonstracao")

    def test_resposta_meta_sem_message_id_nao_e_considerada_enviada(self):
        with (
            patch.object(main, "WHATSAPP_SEND_ENABLED", True),
            patch.object(main, "WHATSAPP_SEND_MODE", "meta"),
            patch.object(main, "WHATSAPP_ACCESS_TOKEN", "token-falso-de-teste"),
            patch.object(main, "WHATSAPP_PHONE_NUMBER_ID", "phone-id-teste"),
            patch.object(main, "resposta_json_http", return_value={"messages": []}),
            patch.object(main, "registrar_envio_whatsapp", return_value=None),
        ):
            resultado = main.enviar_mensagem_whatsapp("5531999999999", "Resposta")

        self.assertEqual(resultado["status"], "erro_desconhecido")
        self.assertFalse(resultado["enviado"])

    def test_erro_503_gemini_usa_fallback(self):
        erro = erro_http_meta(503, {"error": {"message": "indisponivel"}})
        with (
            patch.dict(os.environ, {
                "GEMINI_ENABLED": "true",
                "GEMINI_API_KEY": "chave-falsa-de-teste",
            }),
            patch.object(gemini_service, "_criar_cliente_gemini", side_effect=erro),
        ):
            analise = gemini_service.analisar_feedback_ia("O atendimento demorou muito")

        self.assertEqual(analise["ia_modelo"], "fallback")
        self.assertIsNotNone(analise["ia_erro"])
        self.assertEqual(analise["sentimento"], "negativo")

    def test_rotas_debug_desativadas_nao_executam_servicos(self):
        client = TestClient(main.app)
        with (
            patch.object(main, "ENABLE_DEBUG_ROUTES", False),
            patch.object(main, "enviar_codigo_email") as smtp,
            patch.object(main, "analisar_feedback_com_ia") as gemini,
            patch.object(main, "processar_mensagem_whatsapp") as processar,
        ):
            respostas = [
                client.get("/debug/env-whatsapp"),
                client.post("/teste-email", json={"email": "teste@example.com"}),
                client.post("/ia/testar", json={"mensagem": "teste"}),
                client.post("/whatsapp/simular-conversa", json={
                    "telefone": "5531999999999",
                    "mensagem": "teste",
                }),
                client.post("/teste/audio", files={"file": ("audio.ogg", b"audio", "audio/ogg")}),
            ]

        self.assertTrue(all(resposta.status_code == 404 for resposta in respostas))
        smtp.assert_not_called()
        gemini.assert_not_called()
        processar.assert_not_called()

    def test_rotas_debug_ativas_funcionam_com_mocks(self):
        client = TestClient(main.app)
        analise = {
            "sentimento": "neutro",
            "categoria": "outro",
            "urgencia": "baixa",
            "resumo": "teste",
            "resposta_sugerida": "Obrigado",
            "ia_modelo": "mock-teste",
            "ia_erro": None,
        }
        processamento = {
            "processado": True,
            "feedback_salvo": True,
            "envio_whatsapp": {"status": "simulado", "enviado": False},
        }
        with (
            patch.object(main, "ENABLE_DEBUG_ROUTES", True),
            patch.object(main, "enviar_codigo_email", return_value="mock") as smtp,
            patch.object(main, "analisar_feedback_com_ia", return_value=analise) as gemini,
            patch.object(main, "processar_mensagem_whatsapp", return_value=processamento) as processar,
        ):
            debug = client.get("/debug/env-whatsapp")
            email = client.post("/teste-email", json={"email": "teste@example.com"})
            ia = client.post("/ia/testar", json={"mensagem": "teste"})
            demo = client.post("/whatsapp/simular-conversa", json={
                "telefone": "5531999999999",
                "mensagem": "teste",
            })

        self.assertEqual([debug.status_code, email.status_code, ia.status_code, demo.status_code], [200, 200, 200, 200])
        self.assertNotIn("token-falso-de-teste", debug.text)
        smtp.assert_called_once()
        gemini.assert_called_once()
        processar.assert_called_once()
        self.assertTrue(processar.call_args.args[0]["modo_demonstracao"])
        self.assertIn("Resposta externa nao enviada", demo.json()["mensagem"])

    def test_assinatura_meta_valida_e_invalida(self):
        corpo = b'{"entry":[]}'
        segredo = "segredo-falso-de-teste"
        assinatura = "sha256=" + hmac.new(segredo.encode(), corpo, hashlib.sha256).hexdigest()
        with (
            patch.object(main, "WHATSAPP_VERIFY_SIGNATURE", True),
            patch.object(main, "META_APP_SECRET", segredo),
        ):
            main.validar_assinatura_webhook_meta(corpo, assinatura)
            with self.assertRaises(HTTPException) as contexto:
                main.validar_assinatura_webhook_meta(corpo, "sha256=invalida")
        self.assertEqual(contexto.exception.status_code, 403)

    def test_health_continua_respondendo_200(self):
        resposta = TestClient(main.app).get("/health")
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json(), {"ok": True, "porta": 8010})


if __name__ == "__main__":
    unittest.main()
