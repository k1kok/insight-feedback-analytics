import re
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
FRONTEND = PROJECT_ROOT / "frontend"


class DeployTests(unittest.TestCase):
    def test_caminhos_locais_dos_htmls(self):
        padrao = re.compile(r'(?:src|href)="([^"#?]+)')
        ausentes = []

        for html in FRONTEND.glob("*.html"):
            conteudo = html.read_text(encoding="utf-8")
            for caminho in padrao.findall(conteudo):
                if caminho.startswith(("http://", "https://", "mailto:", "tel:")):
                    continue
                destino = (FRONTEND / caminho).resolve()
                if not destino.exists():
                    ausentes.append(f"{html.name}: {caminho}")

        self.assertEqual(ausentes, [])

    def test_frontend_nao_contem_segredos(self):
        padroes_proibidos = (
            "SUPABASE_SERVICE_ROLE_KEY",
            "EMAIL_PASSWORD",
            "WHATSAPP_ACCESS_TOKEN",
            "sb_secret_",
        )
        ocorrencias = []
        for arquivo in FRONTEND.rglob("*"):
            if not arquivo.is_file():
                continue
            texto = arquivo.read_text(encoding="utf-8", errors="ignore")
            for padrao in padroes_proibidos:
                if padrao in texto:
                    ocorrencias.append(f"{arquivo.relative_to(FRONTEND)}: {padrao}")
        self.assertEqual(ocorrencias, [])

    def test_url_do_render_esta_centralizada(self):
        config = (FRONTEND / "js" / "config.js").read_text(encoding="utf-8")
        self.assertIn("window.API_BASE_URL", config)
        self.assertIn("baseUrl: window.API_BASE_URL", config)

        outros_js = [
            arquivo for arquivo in (FRONTEND / "js").glob("*.js")
            if arquivo.name != "config.js"
        ]
        for arquivo in outros_js:
            texto = arquivo.read_text(encoding="utf-8")
            self.assertNotIn("localhost", texto)
            self.assertNotIn("127.0.0.1", texto)
            self.assertNotIn(".onrender.com", texto)

    def test_chamadas_usam_configuracao_central(self):
        api = (FRONTEND / "js" / "api.js").read_text(encoding="utf-8")
        self.assertIn("window.API_BASE_URL", api)
        self.assertIn("montarUrlApi", api)
        self.assertNotRegex(api, r'fetch\(\s*["\']https?://')

    def test_render_e_netlify_estao_configurados(self):
        render = (PROJECT_ROOT / "render.yaml").read_text(encoding="utf-8")
        netlify = (PROJECT_ROOT / "netlify.toml").read_text(encoding="utf-8")
        self.assertIn("rootDir: backend", render)
        self.assertIn(
            "python -m uvicorn main:app --host 0.0.0.0 --port $PORT",
            render,
        )
        self.assertIn("healthCheckPath: /health", render)
        self.assertIn('publish = "deploy/frontend"', netlify)
        self.assertFalse((FRONTEND / "netlify.toml").exists())

    def test_variaveis_esperadas_estao_documentadas(self):
        exemplo = (PROJECT_ROOT / "backend" / ".env.example").read_text(
            encoding="utf-8"
        )
        esperadas = (
            "SUPABASE_URL",
            "SUPABASE_ANON_KEY",
            "SUPABASE_SERVICE_ROLE_KEY",
            "CADASTRO_CODIGO_SECRET",
            "CADASTRO_CODIGO_MINUTOS",
            "FRONTEND_URL",
            "SMTP_HOST",
            "SMTP_PASSWORD",
            "EMAIL_TRANSPORT",
            "BREVO_API_KEY",
            "GEMINI_API_KEY",
            "WHATSAPP_SEND_ENABLED",
            "WHATSAPP_SEND_RESPONSES",
            "WHATSAPP_VERIFY_SIGNATURE",
            "META_APP_SECRET",
            "ENABLE_DEBUG_ROUTES",
        )
        for variavel in esperadas:
            self.assertRegex(exemplo, rf"(?m)^{variavel}=")
        self.assertNotIn("CADASTRO_EMAIL_MODE", exemplo)

    def test_sql_rls_e_nao_destrutivo(self):
        sql = (PROJECT_ROOT / "supabase" / "correcoes.sql").read_text(
            encoding="utf-8"
        ).lower()
        self.assertNotRegex(sql, r"(?m)^\s*drop\s+table")
        self.assertNotRegex(sql, r"(?m)^\s*delete\s+from")
        self.assertNotIn("disable row level security", sql)
        self.assertIn("enable row level security", sql)
        self.assertIn("funcionarios_select_proprio", sql)
        self.assertIn("empresas_select_empresa_do_usuario", sql)
        self.assertIn("feedbacks_select_empresa_do_usuario", sql)
        self.assertNotRegex(sql, r"grant\s+.*(?:insert|update|delete).*to authenticated")
        self.assertNotRegex(
            sql,
            r"grant\s+select\s*\([^)]*token_cadastro[^)]*\)\s*on\s+public\.empresas",
        )


if __name__ == "__main__":
    unittest.main()
