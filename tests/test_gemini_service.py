import io
import json
import os
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

from google.genai import errors


PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from services import gemini_service  # noqa: E402


MODELO_ATUAL = "gemini-3.5-flash"
CHAVE_TESTE = "chave-secreta-falsa-nao-real"


def contexto_cliente():
    contexto = MagicMock()
    cliente = MagicMock()
    contexto.__enter__.return_value = cliente
    contexto.__exit__.return_value = False
    return contexto, cliente


def resposta_texto_json():
    return Mock(text=json.dumps({
        "sentimento": "positivo",
        "categoria": "atendimento",
        "urgencia": "baixa",
        "resumo_ia": "Cliente elogiou o atendimento.",
        "cliente_precisa_retorno": False,
    }), parsed=None)


class GeminiServiceTests(unittest.TestCase):
    def test_modelo_padrao_e_api_sao_estaveis_e_explicitos(self):
        with patch.dict(os.environ, {"GEMINI_MODEL": ""}):
            self.assertEqual(gemini_service.obter_gemini_model(), MODELO_ATUAL)
        self.assertEqual(gemini_service.GEMINI_API_VERSION, "v1beta")

    def test_texto_usa_google_genai_e_registra_inicio_e_sucesso(self):
        contexto, cliente = contexto_cliente()
        cliente.models.generate_content.return_value = resposta_texto_json()
        saida = io.StringIO()

        with (
            patch.dict(os.environ, {
                "GEMINI_ENABLED": "true",
                "GEMINI_API_KEY": CHAVE_TESTE,
                "GEMINI_MODEL": MODELO_ATUAL,
            }),
            patch.object(
                gemini_service,
                "_criar_cliente_gemini",
                return_value=contexto,
            ) as criar_cliente,
            redirect_stdout(saida),
        ):
            resultado = gemini_service.analisar_feedback_ia(
                "O atendimento foi excelente."
            )

        criar_cliente.assert_called_once_with(CHAVE_TESTE)
        chamada = cliente.models.generate_content.call_args
        self.assertEqual(chamada.kwargs["model"], MODELO_ATUAL)
        self.assertEqual(chamada.kwargs["config"].response_mime_type, "application/json")
        self.assertIs(
            chamada.kwargs["config"].response_schema,
            gemini_service.AnaliseFeedbackTexto,
        )
        self.assertEqual(resultado["ia_modelo"], MODELO_ATUAL)
        self.assertIsNone(resultado["ia_erro"])
        logs = saida.getvalue()
        self.assertIn("iniciando analise de texto", logs)
        self.assertIn("analise de texto concluida", logs)
        self.assertIn(f"modelo={MODELO_ATUAL}", logs)
        self.assertNotIn(CHAVE_TESTE, logs)

    def test_feedback_negativo_gera_resposta_sugerida_especifica(self):
        contexto, cliente = contexto_cliente()
        cliente.models.generate_content.return_value = Mock(
            text=json.dumps({
                "sentimento": "negativo",
                "categoria": "prazo",
                "urgencia": "alta",
                "resumo_ia": "Cliente relata atraso na entrega do pedido 42.",
                "resposta_sugerida": (
                    "Olá! Sentimos muito pelo atraso na entrega do pedido 42. "
                    "Vamos verificar o ocorrido com atenção."
                ),
                "cliente_precisa_retorno": True,
            }),
            parsed=None,
        )

        with (
            patch.dict(os.environ, {
                "GEMINI_ENABLED": "true",
                "GEMINI_API_KEY": CHAVE_TESTE,
                "GEMINI_MODEL": MODELO_ATUAL,
            }),
            patch.object(gemini_service, "_criar_cliente_gemini", return_value=contexto),
        ):
            resultado = gemini_service.analisar_feedback_ia(
                "Meu pedido 42 esta atrasado ha cinco dias."
            )

        self.assertEqual(resultado["sentimento"], "negativo")
        self.assertIn("pedido 42", resultado["resposta_sugerida"])
        self.assertIn("atraso", resultado["resposta_sugerida"])

    def test_feedback_neutro_gera_resposta_sugerida_especifica(self):
        contexto, cliente = contexto_cliente()
        cliente.models.generate_content.return_value = Mock(
            text=json.dumps({
                "sentimento": "neutro",
                "categoria": "preco",
                "urgencia": "baixa",
                "resumo_ia": "Cliente solicita informação sobre a cobrança de julho.",
                "resposta_sugerida": (
                    "Olá! Obrigado pela mensagem sobre a cobrança de julho. "
                    "Vamos conferir as informações com atenção."
                ),
                "cliente_precisa_retorno": True,
            }),
            parsed=None,
        )

        with (
            patch.dict(os.environ, {
                "GEMINI_ENABLED": "true",
                "GEMINI_API_KEY": CHAVE_TESTE,
                "GEMINI_MODEL": MODELO_ATUAL,
            }),
            patch.object(gemini_service, "_criar_cliente_gemini", return_value=contexto),
        ):
            resultado = gemini_service.analisar_feedback_ia(
                "Gostaria de entender a cobranca do mes de julho."
            )

        self.assertEqual(resultado["sentimento"], "neutro")
        self.assertIn("cobrança de julho", resultado["resposta_sugerida"])

    def test_erro_404_mantem_fallback_e_remove_chave_dos_logs(self):
        contexto, cliente = contexto_cliente()
        erro = errors.APIError(404, {
            "error": {
                "message": (
                    "Modelo indisponivel em endpoint?key=" + CHAVE_TESTE
                ),
            },
        })
        cliente.models.generate_content.side_effect = erro
        saida = io.StringIO()

        with (
            patch.dict(os.environ, {
                "GEMINI_ENABLED": "true",
                "GEMINI_API_KEY": CHAVE_TESTE,
                "GEMINI_MODEL": MODELO_ATUAL,
            }),
            patch.object(
                gemini_service,
                "_criar_cliente_gemini",
                return_value=contexto,
            ),
            redirect_stdout(saida),
        ):
            resultado = gemini_service.analisar_feedback_ia(
                "O atendimento demorou muito."
            )

        self.assertEqual(resultado["ia_modelo"], "fallback")
        self.assertIn("demorou muito", resultado["resposta_sugerida"])
        self.assertIn("HTTP 404", resultado["ia_erro"])
        self.assertIn("[REDACTED]", resultado["ia_erro"])
        self.assertNotIn(CHAVE_TESTE, resultado["ia_erro"])
        logs = saida.getvalue()
        self.assertIn("falhou; usando fallback", logs)
        self.assertIn(f"modelo={MODELO_ATUAL}", logs)
        self.assertNotIn(CHAVE_TESTE, logs)

    def test_audio_usa_o_mesmo_cliente_google_genai(self):
        contexto, cliente = contexto_cliente()
        resposta = Mock(
            text=json.dumps({"transcricao": "Audio entendido."}),
            parsed=None,
        )

        with (
            patch.object(
                gemini_service,
                "_criar_cliente_gemini",
                return_value=contexto,
            ) as criar_cliente,
            patch.object(
                gemini_service,
                "_gerar_conteudo_com_arquivo",
                return_value=resposta,
            ) as gerar,
        ):
            dados = gemini_service._analisar_audio_por_arquivo(
                "audio.ogg",
                "audio/ogg",
                "Transcreva",
                MODELO_ATUAL,
                CHAVE_TESTE,
            )

        criar_cliente.assert_called_once_with(CHAVE_TESTE)
        gerar.assert_called_once_with(
            cliente,
            MODELO_ATUAL,
            "audio.ogg",
            "audio/ogg",
            "Transcreva",
        )
        self.assertEqual(dados["transcricao"], "Audio entendido.")

    def test_audio_registra_modelo_inicio_e_sucesso_sem_chave(self):
        analise = {
            "transcricao": "Atendimento muito bom.",
            "resumo": "Cliente elogiou o atendimento.",
            "sentimento": "positivo",
            "categoria": "atendimento",
            "tags": ["elogio"],
            "emocao": "satisfeito",
            "confianca": 0.95,
        }
        saida = io.StringIO()

        with (
            patch.dict(os.environ, {
                "GEMINI_API_KEY": CHAVE_TESTE,
                "GEMINI_MODEL": MODELO_ATUAL,
                "ENABLE_AUDIO_ANALYSIS": "true",
            }),
            patch.object(
                gemini_service,
                "_analisar_audio_por_arquivo",
                return_value=analise,
            ),
            redirect_stdout(saida),
        ):
            resultado = gemini_service.analisar_audio_feedback_ia(
                b"audio-de-teste",
                "audio/ogg",
            )

        self.assertEqual(resultado["ia_modelo"], MODELO_ATUAL)
        logs = saida.getvalue()
        self.assertIn("iniciando analise de audio", logs)
        self.assertIn("analise de audio concluida", logs)
        self.assertIn(f"modelo={MODELO_ATUAL}", logs)
        self.assertNotIn(CHAVE_TESTE, logs)


if __name__ == "__main__":
    unittest.main()
