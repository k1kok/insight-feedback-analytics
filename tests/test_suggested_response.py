import json
import subprocess
import sys
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from unittest.mock import patch


PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
FRONTEND_FEEDBACKS = PROJECT_ROOT / "frontend" / "js" / "feedbacks.js"
DEPLOY_FEEDBACKS = PROJECT_ROOT / "deploy" / "frontend" / "js" / "feedbacks.js"
sys.path.insert(0, str(BACKEND_DIR))

import main  # noqa: E402


SUGESTAO = (
    "Olá! Sentimos muito pelo atraso do pedido 42. "
    "Vamos verificar o ocorrido com atenção."
)


def executar_node(codigo: str) -> str:
    resultado = subprocess.run(
        ["node", "-e", codigo],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return resultado.stdout.strip()


class SuggestedResponseTests(unittest.TestCase):
    def test_sugestao_e_salva_e_aparece_na_resposta_da_api_sem_envio_automatico(self):
        analise = {
            "sentimento": "negativo",
            "categoria": "prazo",
            "urgencia": "alta",
            "resumo": "Cliente relata atraso do pedido 42.",
            "resumo_ia": "Cliente relata atraso do pedido 42.",
            "resposta_sugerida": SUGESTAO,
            "cliente_precisa_retorno": True,
            "ia_modelo": "gemini-3.5-flash",
            "ia_processado_em": "2026-07-13T12:00:00+00:00",
            "ia_erro": None,
        }

        def salvar(dados):
            return [{**dados, "id": "feedback-42"}]

        with (
            patch.object(main, "analisar_feedback_ia", return_value=analise),
            patch.object(main, "inserir_feedback", side_effect=salvar) as inserir,
            patch.object(main, "enviar_mensagem_whatsapp") as enviar,
            patch.object(main, "resposta_json_http") as graph_api,
        ):
            resposta = main.salvar_feedback_manual(
                {
                    "cliente": "Cliente WhatsApp",
                    "telefone": "5531999991234",
                    "mensagem": "Meu pedido 42 esta atrasado.",
                    "origem": "whatsapp",
                },
                dados={"funcionario": {"empresa_id": "empresa-teste"}},
            )

        dados_inseridos = inserir.call_args.args[0]
        self.assertEqual(dados_inseridos["resposta_sugerida"], SUGESTAO)
        self.assertEqual(resposta["analise"]["resposta_sugerida"], SUGESTAO)
        self.assertEqual(resposta["dados_salvos"][0]["resposta_sugerida"], SUGESTAO)
        enviar.assert_not_called()
        graph_api.assert_not_called()

    def test_modal_exibe_mensagem_e_responder_abre_whatsapp_com_texto_codificado(self):
        arquivo = json.dumps(str(FRONTEND_FEEDBACKS))
        feedback = json.dumps({
            "id": "feedback-42",
            "nome": "Cliente WhatsApp",
            "telefone": "(31) 99999-1234",
            "mensagem": "Meu pedido 42 esta atrasado.",
            "sentimento": "negativo",
            "status": "recebida",
            "prioridade": "alta",
            "resposta_sugerida": SUGESTAO,
            "resumo_ia": "Cliente relata atraso do pedido 42.",
            "ia_modelo": "gemini-3.5-flash",
            "origem": "whatsapp",
            "tipo": "texto",
            "data": "2026-07-13T12:00:00+00:00",
        }, ensure_ascii=False)
        codigo = f'''
          const fs = require("fs"), vm = require("vm");
          let urlAberta = "";
          const feedback = {feedback};
          const contexto = {{
            AppState: {{ feedbacks: [feedback] }},
            localStorage: {{ getItem:()=>null, setItem:()=>{{}} }},
            toast: ()=>{{}},
            normalizarSentimento: (v)=>v || "neutro",
            normalizarStatusFeedback: (v)=>v || "recebida",
            limparTelefoneFeedback: (v)=>v,
            classeBadgeSentimento: ()=>"badge",
            classeBadgeStatus: ()=>"badge",
            rotuloSentimento: (v)=>v,
            rotuloStatus: (v)=>v,
            rotuloPrioridade: (v)=>v,
            formatarDataCompleta: (v)=>v,
            escaparHtml: (v)=>String(v ?? "")
              .replaceAll("&", "&amp;")
              .replaceAll("<", "&lt;")
              .replaceAll(">", "&gt;"),
          }};
          contexto.window = contexto;
          contexto.window.open = (url) => {{ urlAberta = url; return {{ opener: null }}; }};
          vm.createContext(contexto);
          vm.runInContext(fs.readFileSync({arquivo}, "utf8"), contexto);
          const html = contexto.montarHtmlDetalhesFeedback(feedback);
          const abriu = contexto.responderFeedbackWhatsApp(encodeURIComponent(feedback.id));
          console.log(JSON.stringify({{ html, abriu, urlAberta }}));
        '''

        dados = json.loads(executar_node(codigo))
        self.assertIn("<h4>Mensagem sugerida</h4>", dados["html"])
        self.assertIn("pedido 42", dados["html"])
        self.assertTrue(dados["abriu"])
        url = urlparse(dados["urlAberta"])
        self.assertEqual(f"{url.scheme}://{url.netloc}{url.path}", "https://wa.me/5531999991234")
        self.assertEqual(parse_qs(url.query)["text"], [SUGESTAO])
        self.assertIn("%20", dados["urlAberta"])

    def test_pacote_deploy_replica_o_comportamento_do_frontend(self):
        self.assertEqual(
            DEPLOY_FEEDBACKS.read_text(encoding="utf-8"),
            FRONTEND_FEEDBACKS.read_text(encoding="utf-8"),
        )


if __name__ == "__main__":
    unittest.main()
