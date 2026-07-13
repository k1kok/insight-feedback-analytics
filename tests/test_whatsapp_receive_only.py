import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient


PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
sys.path.insert(0, str(BACKEND_DIR))

import main  # noqa: E402


EMPRESA_TESTE = "empresa-apresentacao"
TELEFONE_TESTE = "5531999999999"
CLIENTE_TESTE = {
    "id": "cliente-apresentacao",
    "nome": "Cliente Apresentacao",
    "local_atendimento": "Unidade Teste",
}
ANALISE_TEXTO = {
    "sentimento": "positivo",
    "categoria": "atendimento",
    "urgencia": "baixa",
    "resumo": "Cliente elogiou o atendimento.",
    "resumo_ia": "Cliente elogiou o atendimento.",
    "resposta_sugerida": "Obrigado pelo feedback.",
    "cliente_precisa_retorno": False,
    "ia_modelo": "gemini-teste",
    "ia_processado_em": "2026-07-13T00:00:00+00:00",
    "ia_erro": None,
}


def payload_meta(message: dict) -> dict:
    return {
        "object": "whatsapp_business_account",
        "entry": [{
            "id": "waba-teste",
            "changes": [{
                "field": "messages",
                "value": {
                    "messaging_product": "whatsapp",
                    "metadata": {
                        "display_phone_number": "15551968659",
                        "phone_number_id": "phone-id-teste",
                    },
                    "contacts": [{
                        "wa_id": TELEFONE_TESTE,
                        "profile": {"name": "Cliente Apresentacao"},
                    }],
                    "messages": [message],
                },
            }],
        }],
    }


def salvar_com_id(dados: dict) -> dict:
    return {**dados, "id": dados.get("id") or "feedback-salvo"}


class WhatsAppReceiveOnlyTests(unittest.TestCase):
    def setUp(self):
        main.WHATSAPP_MESSAGE_IDS_EM_PROCESSAMENTO.clear()
        self.client = TestClient(main.app)

    def test_get_e_post_webhook_permanecem_ativos(self):
        rotas = {
            (rota.path, metodo)
            for rota in main.app.routes
            for metodo in (getattr(rota, "methods", None) or set())
        }
        self.assertIn(("/webhook/whatsapp", "GET"), rotas)
        self.assertIn(("/webhook/whatsapp", "POST"), rotas)

        with patch.object(main, "WHATSAPP_VERIFY_TOKEN", "token-seguro-teste"):
            resposta = self.client.get(
                "/webhook/whatsapp",
                params={
                    "hub.mode": "subscribe",
                    "hub.verify_token": "token-seguro-teste",
                    "hub.challenge": "123456",
                },
            )
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.text, "123456")

    def test_barreira_interna_tambem_bloqueia_post_para_meta(self):
        with (
            patch.object(main, "WHATSAPP_SEND_RESPONSES", False),
            patch.object(main, "WHATSAPP_SEND_ENABLED", True),
            patch.object(main, "WHATSAPP_SEND_MODE", "meta"),
            patch.object(main, "WHATSAPP_ACCESS_TOKEN", "token-nao-utilizado"),
            patch.object(main, "WHATSAPP_PHONE_NUMBER_ID", "phone-id-nao-utilizado"),
            patch.object(main, "resposta_json_http") as graph_post,
        ):
            resultado = main.enviar_mensagem_whatsapp(
                TELEFONE_TESTE,
                "Esta resposta nao pode sair.",
                empresa_id=EMPRESA_TESTE,
            )

        graph_post.assert_not_called()
        self.assertEqual(resultado["status"], "desabilitado")
        self.assertEqual(resultado["categoria"], "respostas_desabilitadas")
        self.assertFalse(resultado["enviado"])

    def test_primeiro_texto_de_telefone_desconhecido_vira_feedback_com_nome_automatico(self):
        mensagem = {
            "from": TELEFONE_TESTE,
            "id": "wamid.receive-only-primeiro-texto",
            "timestamp": "1783900799",
            "type": "text",
            "text": {"body": "Ola"},
        }

        with (
            patch.object(main, "EMPRESA_ID_DEFAULT", EMPRESA_TESTE),
            patch.object(main, "WHATSAPP_SEND_RESPONSES", False),
            patch.object(main, "WHATSAPP_SEND_ENABLED", True),
            patch.object(main, "WHATSAPP_SEND_MODE", "meta"),
            patch.object(main, "WHATSAPP_AUTO_REPLY", True),
            patch.object(main, "WHATSAPP_VERIFY_SIGNATURE", False),
            patch.object(main, "buscar_feedback_por_id", return_value=None),
            patch.object(main, "buscar_cliente_whatsapp", return_value=None),
            patch.object(main, "buscar_sessao_whatsapp") as buscar_sessao,
            patch.object(main, "salvar_sessao_whatsapp") as salvar_sessao,
            patch.object(main, "salvar_cliente_whatsapp") as salvar_cliente,
            patch.object(main, "analisar_feedback_ia", return_value=ANALISE_TEXTO) as analisar,
            patch.object(main, "salvar_feedback_whatsapp", side_effect=salvar_com_id) as salvar,
            patch.object(main, "enviar_mensagem_whatsapp") as enviar,
            patch.object(main, "resposta_json_http") as graph_post,
        ):
            resposta = self.client.post("/webhook/whatsapp", json=payload_meta(mensagem))

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json(), {"ok": True})
        analisar.assert_called_once_with("Ola")
        salvar.assert_called_once()
        feedback = salvar.call_args.args[0]
        self.assertEqual(feedback["mensagem"], "Ola")
        self.assertEqual(feedback["cliente"], "Cliente WhatsApp")
        self.assertIsNone(feedback["cliente_id"])
        self.assertEqual(feedback["telefone"], TELEFONE_TESTE)
        self.assertEqual(feedback["origem"], "whatsapp")
        buscar_sessao.assert_not_called()
        salvar_sessao.assert_not_called()
        salvar_cliente.assert_not_called()
        enviar.assert_not_called()
        graph_post.assert_not_called()

    def test_texto_de_cliente_existente_mantem_nome_e_e_salvo_sem_envio(self):
        mensagem = {
            "from": TELEFONE_TESTE,
            "id": "wamid.receive-only-texto",
            "timestamp": "1783900800",
            "type": "text",
            "text": {"body": "O atendimento foi excelente e muito rapido."},
        }

        with (
            patch.object(main, "EMPRESA_ID_DEFAULT", EMPRESA_TESTE),
            patch.object(main, "WHATSAPP_SEND_RESPONSES", False),
            patch.object(main, "WHATSAPP_SEND_ENABLED", True),
            patch.object(main, "WHATSAPP_SEND_MODE", "meta"),
            patch.object(main, "WHATSAPP_AUTO_REPLY", True),
            patch.object(main, "WHATSAPP_VERIFY_SIGNATURE", False),
            patch.object(main, "buscar_feedback_por_id", return_value=None),
            patch.object(main, "buscar_sessao_whatsapp") as buscar_sessao,
            patch.object(main, "buscar_cliente_whatsapp", return_value=CLIENTE_TESTE),
            patch.object(main, "salvar_sessao_whatsapp") as salvar_sessao,
            patch.object(main, "analisar_feedback_ia", return_value=ANALISE_TEXTO) as analisar,
            patch.object(main, "salvar_feedback_whatsapp", side_effect=salvar_com_id) as salvar,
            patch.object(main, "enviar_mensagem_whatsapp") as enviar,
            patch.object(main, "resposta_json_http") as graph_post,
        ):
            resposta = self.client.post("/webhook/whatsapp", json=payload_meta(mensagem))

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json(), {"ok": True})
        analisar.assert_called_once_with("O atendimento foi excelente e muito rapido.")
        salvar.assert_called_once()
        feedback = salvar.call_args.args[0]
        self.assertEqual(feedback["empresa_id"], EMPRESA_TESTE)
        self.assertEqual(feedback["origem"], "whatsapp")
        self.assertEqual(feedback["tipo"], "text")
        self.assertEqual(feedback["cliente"], CLIENTE_TESTE["nome"])
        self.assertEqual(feedback["cliente_id"], CLIENTE_TESTE["id"])
        self.assertEqual(feedback["ia_modelo"], "gemini-teste")
        buscar_sessao.assert_not_called()
        salvar_sessao.assert_not_called()
        enviar.assert_not_called()
        graph_post.assert_not_called()

    def test_primeiro_audio_de_telefone_desconhecido_vira_feedback_sem_envio(self):
        mensagem = {
            "from": TELEFONE_TESTE,
            "id": "wamid.receive-only-audio",
            "timestamp": "1783900801",
            "type": "audio",
            "audio": {
                "id": "media-audio-teste",
                "mime_type": "audio/ogg",
                "sha256": "sha256-teste",
                "voice": True,
            },
        }
        analise_audio = {
            **ANALISE_TEXTO,
            "transcricao": "O atendimento foi excelente.",
            "tags": ["elogio"],
            "emocao": "satisfacao",
        }

        with (
            patch.object(main, "EMPRESA_ID_DEFAULT", EMPRESA_TESTE),
            patch.object(main, "WHATSAPP_SEND_RESPONSES", False),
            patch.object(main, "WHATSAPP_SEND_ENABLED", True),
            patch.object(main, "WHATSAPP_SEND_MODE", "meta"),
            patch.object(main, "WHATSAPP_AUTO_REPLY", True),
            patch.object(main, "WHATSAPP_VERIFY_SIGNATURE", False),
            patch.object(main, "ENABLE_AUDIO_ANALYSIS", True),
            patch.object(main, "buscar_feedback_por_id", return_value=None),
            patch.object(main, "buscar_sessao_whatsapp") as buscar_sessao,
            patch.object(main, "buscar_cliente_whatsapp", return_value=None),
            patch.object(main, "salvar_sessao_whatsapp") as salvar_sessao,
            patch.object(main, "consultar_midia_whatsapp", return_value={
                "url": "https://midia.meta.test/audio",
                "mime_type": "audio/ogg",
            }) as consultar_midia,
            patch.object(main, "baixar_bytes_midia_whatsapp", return_value=b"audio-teste") as baixar_audio,
            patch.object(main, "analisar_audio_feedback_ia", return_value=analise_audio) as analisar_audio,
            patch.object(main, "salvar_feedback_whatsapp", side_effect=salvar_com_id) as salvar,
            patch.object(main, "enviar_mensagem_whatsapp") as enviar,
            patch.object(main, "resposta_json_http") as graph_post,
        ):
            resposta = self.client.post("/webhook/whatsapp", json=payload_meta(mensagem))

        self.assertEqual(resposta.status_code, 200)
        consultar_midia.assert_called_once_with("media-audio-teste")
        baixar_audio.assert_called_once_with("https://midia.meta.test/audio")
        analisar_audio.assert_called_once_with(
            b"audio-teste",
            "audio/ogg",
            nome_arquivo="media-audio-teste.audio",
        )
        salvar.assert_called_once()
        feedback = salvar.call_args.args[0]
        self.assertEqual(feedback["empresa_id"], EMPRESA_TESTE)
        self.assertEqual(feedback["tipo"], "audio")
        self.assertEqual(feedback["cliente"], "Cliente WhatsApp")
        self.assertIsNone(feedback["cliente_id"])
        self.assertEqual(feedback["telefone"], TELEFONE_TESTE)
        self.assertEqual(feedback["origem"], "whatsapp")
        self.assertEqual(feedback["transcricao_audio"], "O atendimento foi excelente.")
        self.assertEqual(feedback["whatsapp_media_id"], "media-audio-teste")
        buscar_sessao.assert_not_called()
        salvar_sessao.assert_not_called()
        enviar.assert_not_called()
        graph_post.assert_not_called()


if __name__ == "__main__":
    unittest.main()
