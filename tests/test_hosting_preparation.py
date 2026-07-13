import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch


PROJECT_ROOT = Path(__file__).resolve().parents[1]
FRONTEND = PROJECT_ROOT / "frontend"
DEPLOY_FRONTEND = PROJECT_ROOT / "deploy" / "frontend"
BACKEND = PROJECT_ROOT / "backend"
sys.path.insert(0, str(BACKEND))

import main  # noqa: E402


def executar_config(hostname):
    config = json.dumps(str(FRONTEND / "js" / "config.js"))
    host = json.dumps(hostname)
    codigo = f'''
      const fs = require("fs"), vm = require("vm");
      const contexto = {{location:{{hostname:{host}}}}};
      contexto.window = contexto;
      vm.createContext(contexto);
      vm.runInContext(fs.readFileSync({config}, "utf8"), contexto);
      console.log(JSON.stringify({{
        api: contexto.API_BASE_URL,
        erro: contexto.API_CONFIG_ERROR,
        local: contexto.EXECUCAO_LOCAL,
        producao: contexto.PRODUCTION_API_URL
      }}));
    '''
    resultado = subprocess.run(
        ["node", "-e", codigo],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    if resultado.returncode:
        raise AssertionError(resultado.stderr)
    return json.loads(resultado.stdout)


class HostingPreparationTests(unittest.TestCase):
    def test_config_local_e_producao_nao_se_confundem(self):
        local = executar_config("127.0.0.1")
        localhost = executar_config("localhost")
        producao = executar_config("site-real-futuro.netlify.app")

        self.assertEqual(local["api"], "http://127.0.0.1:8010")
        self.assertEqual(localhost["api"], "http://127.0.0.1:8010")
        self.assertTrue(local["local"])
        self.assertFalse(producao["local"])
        self.assertEqual(producao["api"], "https://insight-api-6cmo.onrender.com")
        self.assertEqual(producao["erro"], "")
        self.assertEqual(producao["producao"], "https://insight-api-6cmo.onrender.com")

    def test_pacote_netlify_tem_somente_arquivos_permitidos(self):
        self.assertTrue(DEPLOY_FRONTEND.is_dir())
        obrigatorios = {
            "index.html", "login.html", "cadastro.html", "dashboard.html",
            "feedback.html", "redefinir-senha.html", "_headers", "_redirects", "css/style.css",
            "css/icons.css", "css/password-recovery.css", "js/config.js", "js/api.js", "js/auth.js",
            "js/messages.js", "js/history.js", "js/feedbacks.js",
            "js/dashboard.js", "js/whatsapp.js", "js/app.js", "js/password-recovery.js",
            "assets/logo4.png", "assets/IMG-20260527-WA0106.png",
        }
        encontrados = {
            arquivo.relative_to(DEPLOY_FRONTEND).as_posix()
            for arquivo in DEPLOY_FRONTEND.rglob("*")
            if arquivo.is_file()
        }
        self.assertEqual(encontrados, obrigatorios)

        proibidos = []
        for arquivo in DEPLOY_FRONTEND.rglob("*"):
            if not arquivo.is_file():
                continue
            nome = arquivo.name.lower()
            if nome == ".env" or nome.startswith(".env."):
                proibidos.append(str(arquivo))
            if arquivo.suffix.lower() in {".py", ".sql", ".zip", ".log", ".pyc"}:
                proibidos.append(str(arquivo))
        self.assertEqual(proibidos, [])

    def test_pacote_netlify_reproduz_frontend_principal(self):
        for destino in DEPLOY_FRONTEND.rglob("*"):
            if not destino.is_file():
                continue
            relativo = destino.relative_to(DEPLOY_FRONTEND)
            origem = FRONTEND / relativo
            self.assertTrue(origem.exists(), relativo)
            self.assertEqual(destino.read_bytes(), origem.read_bytes(), relativo)

    def test_pacote_nao_contem_segredos_caminhos_windows_ou_porta_8000(self):
        padroes_segredos = (
            "SUPABASE_SERVICE_ROLE_KEY", "WHATSAPP_ACCESS_TOKEN",
            "SMTP_PASSWORD", "BREVO_API_KEY", "GEMINI_API_KEY", "META_APP_SECRET", "sb_secret_",
        )
        for arquivo in DEPLOY_FRONTEND.rglob("*"):
            if not arquivo.is_file() or (
                arquivo.suffix.lower() not in {".html", ".css", ".js", ".txt"}
                and arquivo.name not in {"_headers", "_redirects"}
            ):
                continue
            texto = arquivo.read_text(encoding="utf-8", errors="ignore")
            for padrao in padroes_segredos:
                self.assertNotIn(padrao, texto, arquivo)
            self.assertNotRegex(texto, r"(?<![A-Za-z])[A-Za-z]:\\(?!/)", arquivo)
            self.assertNotRegex(texto, r"(?:localhost|127\.0\.0\.1):8000", arquivo)

    def test_netlify_tem_uma_configuracao_canonica(self):
        raiz = (PROJECT_ROOT / "netlify.toml").read_text(encoding="utf-8")
        self.assertIn('publish = "deploy/frontend"', raiz)
        self.assertFalse((FRONTEND / "netlify.toml").exists())
        redirects = (FRONTEND / "_redirects").read_text(encoding="utf-8")
        self.assertIn("/redefinir-senha  /redefinir-senha.html  200", redirects)
        self.assertIn("/*  /index.html  200", redirects)
        headers = (FRONTEND / "_headers").read_text(encoding="utf-8")
        for cabecalho in (
            "X-Content-Type-Options", "Referrer-Policy", "Permissions-Policy",
            "X-Frame-Options", "Content-Security-Policy", "Cache-Control",
        ):
            self.assertIn(cabecalho, headers)
        self.assertIn("https://cdn.jsdelivr.net", headers)

    def test_render_aponta_para_backend_e_mantem_modo_seguro(self):
        render = (PROJECT_ROOT / "render.yaml").read_text(encoding="utf-8")
        self.assertIn("rootDir: backend", render)
        self.assertIn("buildCommand: pip install -r requirements.txt", render)
        self.assertIn("startCommand: python -m uvicorn main:app --host 0.0.0.0 --port $PORT", render)
        self.assertIn("healthCheckPath: /health", render)
        self.assertRegex(render, r"(?s)key: WHATSAPP_SEND_ENABLED\s+value: \"false\"")
        self.assertRegex(render, r"(?s)key: WHATSAPP_SEND_RESPONSES\s+value: \"false\"")
        self.assertRegex(render, r"(?s)key: ENABLE_DEBUG_ROUTES\s+value: \"false\"")
        self.assertRegex(render, r"(?s)key: WHATSAPP_VERIFY_SIGNATURE\s+value: \"false\"")
        self.assertNotIn("COLOCAR_URL_DO_RENDER_AQUI", render)
        self.assertEqual((BACKEND / ".python-version").read_text().strip(), "3.14.4")

    def test_render_declara_variaveis_reais_sem_valores_secretos(self):
        render = (PROJECT_ROOT / "render.yaml").read_text(encoding="utf-8")
        secretas = (
            "SUPABASE_URL", "SUPABASE_ANON_KEY", "SUPABASE_SERVICE_ROLE_KEY",
            "SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD", "SMTP_FROM",
            "GEMINI_API_KEY", "WHATSAPP_VERIFY_TOKEN", "WHATSAPP_ACCESS_TOKEN",
            "WHATSAPP_PHONE_NUMBER_ID", "META_APP_SECRET", "EMPRESA_ID_DEFAULT",
        )
        for chave in secretas:
            self.assertRegex(render, rf"(?s)key: {chave}\s+sync: false")

    def test_requirements_cobrem_importacoes_de_producao(self):
        requirements = (BACKEND / "requirements.txt").read_text(encoding="utf-8").lower()
        esperadas = (
            "fastapi==", "uvicorn==", "supabase==", "python-dotenv==",
            "httpx==", "python-multipart==", "google-genai==", "imageio-ffmpeg==",
        )
        for dependencia in esperadas:
            self.assertIn(dependencia, requirements)

    def test_cors_e_controlado_e_configuravel(self):
        codigo = (BACKEND / "main.py").read_text(encoding="utf-8")
        self.assertIn('"http://127.0.0.1:5500"', codigo)
        self.assertIn('"http://localhost:5500"', codigo)
        self.assertIn('os.getenv("FRONTEND_URL", "")', codigo)
        self.assertIn('os.getenv("CORS_ALLOW_ORIGINS", "")', codigo)
        self.assertIn('origem_limpa != "*"', codigo)
        self.assertNotIn("allow_origin_regex", codigo)
        self.assertNotIn('allow_origins=["*"]', codigo)

    def test_health_aceita_port_render_sem_servicos_externos(self):
        with patch.dict(os.environ, {"PORT": "10000"}):
            self.assertEqual(main.health(), {"ok": True, "porta": 10000})
        with patch.dict(os.environ, {"PORT": "invalida"}):
            self.assertEqual(main.health(), {"ok": True, "porta": 8010})

    def test_gitignore_protege_artefatos_locais(self):
        gitignore = (PROJECT_ROOT / ".gitignore").read_text(encoding="utf-8")
        for padrao in (".env.*", "!*.env.example", "venv/", "__pycache__/", "*.log", "*.zip", "frontend-backup-*/", ".vscode/"):
            self.assertIn(padrao, gitignore)

    def test_documentacao_e_checklist_existem(self):
        deploy = (PROJECT_ROOT / "DEPLOY.md").read_text(encoding="utf-8")
        checklist = (PROJECT_ROOT / "CHECKLIST_HOSPEDAGEM.md").read_text(encoding="utf-8")
        for parte in ("Parte A", "Parte B", "Parte C", "Parte D", "Parte E", "Parte F", "Parte G", "Parte H"):
            self.assertIn(parte, deploy)
        self.assertIn("deploy\\frontend", deploy)
        self.assertIn("WHATSAPP_SEND_ENABLED=false", deploy)
        self.assertIn("WHATSAPP_SEND_RESPONSES=false", deploy)
        self.assertIn("- [ ]", checklist)


if __name__ == "__main__":
    unittest.main()
