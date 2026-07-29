import re
import sys
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND = PROJECT_ROOT / "backend"
sys.path.insert(0, str(BACKEND))

import main  # noqa: E402


class PortfolioReadinessTests(unittest.TestCase):
    def test_documentacao_basica_existe(self):
        obrigatorios = (
            "README.md",
            "CONTRIBUTING.md",
            "LICENSE",
            ".env.example",
            "docs/ARQUITETURA.md",
            "docs/SEGURANCA.md",
            "docs/EXECUCAO_LOCAL.md",
            "docs/PORTFOLIO.md",
            "screenshots/README.md",
        )
        for relativo in obrigatorios:
            self.assertTrue((PROJECT_ROOT / relativo).is_file(), relativo)

    def test_readme_documenta_execucao_local_e_limitacoes(self):
        readme = (PROJECT_ROOT / "README.md").read_text(encoding="utf-8")
        for trecho in (
            "## Sobre o projeto",
            "## Problema resolvido",
            "## Funcionalidades",
            "## Tecnologias",
            "## Screenshots",
            "## Estrutura",
            "## Instalação",
            "## Configuração do ambiente",
            "--port 8010",
            "python -m http.server 5500 --directory frontend",
            "## Executar os testes",
            "## Status das integrações",
            "## Limitações conhecidas",
            "## Próximas melhorias",
            "## Autor",
        ):
            self.assertIn(trecho, readme)

    def test_exemplos_de_ambiente_nao_contem_valores_reais(self):
        proibidos = (
            r"AIza[0-9A-Za-z_-]{30,}",
            r"sb_secret_[0-9A-Za-z_-]+",
            r"xkeysib-[0-9A-Za-z_-]+",
            r"EAA[0-9A-Za-z]{30,}",
            r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",
        )
        for relativo in (".env.example", "backend/.env.example"):
            conteudo = (PROJECT_ROOT / relativo).read_text(encoding="utf-8")
            for padrao in proibidos:
                self.assertNotRegex(conteudo, padrao, relativo)
            self.assertIn("SUPABASE_SERVICE_ROLE_KEY=sua-chave-service-role", conteudo)
            self.assertIn("WHATSAPP_SEND_ENABLED=false", conteudo)

    def test_documentos_publicos_nao_expoem_caminho_windows(self):
        for pasta in (PROJECT_ROOT / "docs", PROJECT_ROOT / "screenshots"):
            for arquivo in pasta.rglob("*.md"):
                conteudo = arquivo.read_text(encoding="utf-8")
                self.assertNotRegex(
                    conteudo,
                    r"(?<![A-Za-z])[A-Za-z]:\\",
                    arquivo.relative_to(PROJECT_ROOT),
                )

    def test_funcoes_de_log_mascaram_identificadores(self):
        self.assertEqual(main.mascarar_telefone("5531999991234"), "55***1234")
        self.assertNotIn(
            "wamid.identificador-completo-123456",
            main.mascarar_identificador("wamid.identificador-completo-123456"),
        )
        self.assertIn("...", main.mascarar_identificador("wamid.identificador-completo-123456"))

    def test_url_de_recuperacao_deriva_do_frontend_configurado(self):
        self.assertTrue(main.FRONTEND_PUBLIC_URL.startswith(("http://", "https://")))
        self.assertEqual(
            main.RECUPERACAO_SENHA_REDIRECT_URL,
            f"{main.FRONTEND_PUBLIC_URL}/redefinir-senha.html",
        )

    def test_payload_de_feedback_exige_mensagem(self):
        with self.assertRaises(Exception):
            main.FeedbackPayload()
        payload = main.FeedbackPayload(mensagem="Feedback ficticio")
        self.assertEqual(payload.mensagem, "Feedback ficticio")

    def test_seed_demo_nao_publica_token_de_cadastro(self):
        seed = (PROJECT_ROOT / "supabase" / "dados_teste.sql").read_text(
            encoding="utf-8"
        )
        self.assertRegex(seed, r"(?s)'99999999000199',\s+null,\s+'ativa'")
        self.assertNotIn("DEMO-INSIGHT-2026", seed)
        self.assertGreaterEqual(seed.count("[DEMO]"), 12)


if __name__ == "__main__":
    unittest.main()
