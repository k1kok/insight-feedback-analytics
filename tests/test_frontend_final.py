import json
import re
import subprocess
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
FRONTEND = PROJECT_ROOT / "frontend"


def executar_node(codigo):
    resultado = subprocess.run(
        ["node", "-e", codigo],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    if resultado.returncode != 0:
        raise AssertionError(resultado.stderr or resultado.stdout)
    return resultado.stdout.strip()


class FrontendFinalTests(unittest.TestCase):
    def test_api_local_esta_centralizada_na_porta_8010(self):
        config = (FRONTEND / "js" / "config.js").read_text(encoding="utf-8")
        self.assertIn('const LOCAL_API_URL = "http://127.0.0.1:8010"', config)
        self.assertIn('const PRODUCTION_API_URL = "https://insight-api-6cmo.onrender.com"', config)
        self.assertIn("HOSTS_LOCAIS.has(window.location.hostname)", config)
        self.assertIn("window.API_BASE_URL = EXECUCAO_LOCAL", config)

        for arquivo in (FRONTEND / "js").glob("*.js"):
            texto = arquivo.read_text(encoding="utf-8")
            if arquivo.name != "config.js":
                self.assertNotIn("http://127.0.0.1:8000", texto)
                self.assertNotIn("http://localhost:8000", texto)
                self.assertNotIn(".onrender.com", texto)
                self.assertNotRegex(texto, r"[A-Za-z]:\\")

    def test_ordem_dos_scripts_e_chart_versionado(self):
        html = (FRONTEND / "index.html").read_text(encoding="utf-8")
        fontes = re.findall(r'<script\s+src="([^"]+)"', html)
        esperados = [
            "chart.js@4.4.7",
            "js/config.js",
            "js/api.js",
            "js/auth.js",
            "js/messages.js",
            "js/history.js",
            "js/feedbacks.js",
            "js/dashboard.js",
            "js/whatsapp.js",
            "js/app.js",
        ]
        posicoes = []
        for esperado in esperados:
            posicoes.append(next(i for i, fonte in enumerate(fontes) if esperado in fonte))
        self.assertEqual(posicoes, sorted(posicoes))
        self.assertNotIn("https://cdn.jsdelivr.net/npm/chart.js\"", html)

    def test_javascripts_passam_na_verificacao_de_sintaxe(self):
        for arquivo in sorted((FRONTEND / "js").glob("*.js")):
            resultado = subprocess.run(
                ["node", "--check", str(arquivo)],
                capture_output=True,
                text=True,
                timeout=20,
                check=False,
            )
            self.assertEqual(resultado.returncode, 0, f"{arquivo.name}: {resultado.stderr}")

    def test_elementos_principais_estao_no_html(self):
        html = (FRONTEND / "index.html").read_text(encoding="utf-8")
        ids = set(re.findall(r'\bid="([^"]+)"', html))
        esperados = {
            "landing", "auth", "cadastro-funcionario", "app", "loginForm",
            "cadastroFuncionarioForm", "app-dashboard", "app-feedbacks",
            "app-historico", "app-whatsapp", "myPieChart", "myBarChart",
            "feedback-list", "historico-list", "systemBackendStatus",
            "systemDatabaseStatus",
        }
        self.assertTrue(esperados.issubset(ids), esperados - ids)
        self.assertEqual(len(ids), len(re.findall(r'\bid="([^"]+)"', html)))

    def test_frontend_nao_expoe_segredos_de_backend(self):
        proibidos = (
            "SUPABASE_SERVICE_ROLE_KEY",
            "WHATSAPP_ACCESS_TOKEN",
            "META_APP_SECRET",
            "SMTP_PASSWORD",
            "BREVO_API_KEY",
            "GEMINI_API_KEY",
            "sb_secret_",
        )
        ocorrencias = []
        for arquivo in FRONTEND.rglob("*"):
            if arquivo.is_file():
                texto = arquivo.read_text(encoding="utf-8", errors="ignore")
                for proibido in proibidos:
                    if proibido in texto:
                        ocorrencias.append(f"{arquivo.relative_to(FRONTEND)}: {proibido}")
        self.assertEqual(ocorrencias, [])

    def test_link_responder_normaliza_telefone_e_rejeita_invalido(self):
        arquivo = json.dumps(str(FRONTEND / "js" / "feedbacks.js"))
        codigo = f'''
          const fs = require("fs"), vm = require("vm");
          const contexto = {{ AppState: {{ feedbacks: [] }}, localStorage: {{ getItem:()=>null, setItem:()=>{{}} }} }};
          contexto.window = contexto;
          vm.createContext(contexto);
          vm.runInContext(fs.readFileSync({arquivo}, "utf8"), contexto);
          console.log(JSON.stringify({{
            valido: contexto.criarLinkWhatsApp("(31) 99999-1234"),
            comPais: contexto.criarLinkWhatsApp("+55 31 99999-1234"),
            invalido: contexto.criarLinkWhatsApp("123")
          }}));
        '''
        dados = json.loads(executar_node(codigo))
        self.assertEqual(dados["valido"], "https://wa.me/5531999991234")
        self.assertEqual(dados["comPais"], "https://wa.me/5531999991234")
        self.assertEqual(dados["invalido"], "")

    def test_logout_limpa_sessao_e_expiracao_e_detectada(self):
        arquivo = json.dumps(str(FRONTEND / "js" / "api.js"))
        codigo = f'''
          const fs = require("fs"), vm = require("vm");
          const dados = new Map();
          const localStorage = {{
            getItem: (k) => dados.has(k) ? dados.get(k) : null,
            setItem: (k,v) => dados.set(k,String(v)),
            removeItem: (k) => dados.delete(k)
          }};
          const contexto = {{
            localStorage,
            AppState: {{ feedbacks:[1], mensagens:[1] }},
            API_CONFIG: {{ rotas:{{}}, timeoutMs:15000 }},
            URL, AbortController,
            setTimeout, clearTimeout,
            crypto: require("crypto").webcrypto
          }};
          contexto.window = contexto;
          vm.createContext(contexto);
          vm.runInContext(fs.readFileSync({arquivo}, "utf8"), contexto);
          localStorage.setItem("insightAccessToken", "token-falso");
          localStorage.setItem("insightRefreshToken", "refresh-falso");
          localStorage.setItem("insightTokenExpiresAt", String(Math.floor(Date.now()/1000)-60));
          localStorage.setItem("insightEmailLembrado", "teste@example.com");
          const expirada = contexto.sessaoExpiradaLocalmente();
          contexto.limparSessaoFuncionario();
          console.log(JSON.stringify({{
            expirada,
            access: localStorage.getItem("insightAccessToken"),
            refresh: localStorage.getItem("insightRefreshToken"),
            emailLembrado: localStorage.getItem("insightEmailLembrado"),
            sessaoValidada: contexto.AppState.sessaoValidada
          }}));
        '''
        dados = json.loads(executar_node(codigo))
        self.assertTrue(dados["expirada"])
        self.assertIsNone(dados["access"])
        self.assertIsNone(dados["refresh"])
        self.assertEqual(dados["emailLembrado"], "teste@example.com")
        self.assertFalse(dados["sessaoValidada"])

    def test_mensagens_http_sao_amigaveis(self):
        arquivo = json.dumps(str(FRONTEND / "js" / "api.js"))
        codigo = f'''
          const fs = require("fs"), vm = require("vm");
          const contexto = {{
            localStorage: {{ getItem:()=>null, setItem:()=>{{}}, removeItem:()=>{{}} }},
            AppState: {{}}, API_CONFIG: {{ rotas:{{login:"/login"}}, timeoutMs:15000 }},
            URL, AbortController, setTimeout, clearTimeout
          }};
          contexto.window = contexto;
          vm.createContext(contexto);
          vm.runInContext(fs.readFileSync({arquivo}, "utf8"), contexto);
          const resposta = (status,url="http://127.0.0.1:8010/feedbacks") => ({{status,url}});
          console.log(JSON.stringify({{
            login: contexto.mensagemErroHttp(resposta(401,"http://127.0.0.1:8010/login"),{{detail:"erro tecnico"}}),
            sessao: contexto.mensagemErroHttp(resposta(401),{{}}),
            limite: contexto.mensagemErroHttp(resposta(429),{{}}),
            servidor: contexto.mensagemErroHttp(resposta(503),{{detail:"stack interno"}}),
            validacao: contexto.mensagemErroHttp(resposta(422),{{}})
          }}));
        '''
        dados = json.loads(executar_node(codigo))
        self.assertEqual(dados["login"], "E-mail ou senha invalidos.")
        self.assertIn("sessao expirou", dados["sessao"])
        self.assertIn("Muitas tentativas", dados["limite"])
        self.assertNotIn("stack interno", dados["servidor"])
        self.assertIn("campos", dados["validacao"])

    def test_validacoes_locais_de_cadastro(self):
        arquivo = json.dumps(str(FRONTEND / "js" / "auth.js"))
        codigo = f'''
          const fs = require("fs"), vm = require("vm");
          const contexto = {{}};
          contexto.window = contexto;
          vm.createContext(contexto);
          vm.runInContext(fs.readFileSync({arquivo}, "utf8"), contexto);
          console.log(JSON.stringify({{
            emailValido: contexto.emailValido("pessoa@empresa.com"),
            emailInvalido: contexto.emailValido("pessoa-sem-dominio"),
            cnpjValido: contexto.cnpjValido("12.345.678/0001-99"),
            cnpjInvalido: contexto.cnpjValido("123")
          }}));
        '''
        dados = json.loads(executar_node(codigo))
        self.assertTrue(dados["emailValido"])
        self.assertFalse(dados["emailInvalido"])
        self.assertTrue(dados["cnpjValido"])
        self.assertFalse(dados["cnpjInvalido"])

    def test_cadastro_bloqueia_submit_duplicado_e_encerra_loading_no_erro(self):
        arquivo = json.dumps(str(FRONTEND / "js" / "auth.js"))
        codigo = f'''
          const fs = require("fs"), vm = require("vm");
          const elementos = {{
            cadastroConfirmacaoEtapa: {{hidden:true}},
            cadastroNome: {{value:"Pessoa Teste"}},
            cadastroEmail: {{value:"pessoa@example.com"}},
            cadastroSenha: {{value:"SenhaSegura123!"}},
            cadastroCargo: {{value:"Atendente"}},
            cadastroCnpj: {{value:"12.345.678/0001-99"}},
            cadastroToken: {{value:"TOKEN-CORRETO"}},
            cadastroFuncionarioBtn: {{disabled:false,textContent:"Enviar codigo"}}
          }};
          let rejeitar, chamadas = 0, mensagem = "";
          const contexto = {{
            document: {{getElementById:(id)=>elementos[id] || null}},
            toast: (texto)=>{{mensagem=texto;}},
            cadastrarFuncionarioApi: ()=>{{
              chamadas += 1;
              return new Promise((_resolve,reject)=>{{rejeitar=reject;}});
            }}
          }};
          contexto.window = contexto;
          vm.createContext(contexto);
          vm.runInContext(fs.readFileSync({arquivo}, "utf8"), contexto);
          (async()=>{{
            const primeira = contexto.cadastrarFuncionario();
            const segunda = contexto.cadastrarFuncionario();
            const bloqueadoDurante = elementos.cadastroFuncionarioBtn.disabled;
            rejeitar(new Error("Falha controlada"));
            await Promise.allSettled([primeira, segunda]);
            console.log(JSON.stringify({{
              chamadas,
              bloqueadoDurante,
              loadingEncerrado: !elementos.cadastroFuncionarioBtn.disabled,
              textoBotao: elementos.cadastroFuncionarioBtn.textContent,
              mensagem
            }}));
          }})();
        '''
        dados = json.loads(executar_node(codigo))
        self.assertEqual(dados["chamadas"], 1)
        self.assertTrue(dados["bloqueadoDurante"])
        self.assertTrue(dados["loadingEncerrado"])
        self.assertEqual(dados["textoBotao"], "Enviar codigo")
        self.assertEqual(dados["mensagem"], "Falha controlada")

    def test_reenvio_de_codigo_tem_rota_interface_e_timeout_proprio(self):
        config = (FRONTEND / "js" / "config.js").read_text(encoding="utf-8")
        api = (FRONTEND / "js" / "api.js").read_text(encoding="utf-8")
        auth = (FRONTEND / "js" / "auth.js").read_text(encoding="utf-8")
        html = (FRONTEND / "index.html").read_text(encoding="utf-8")
        self.assertIn('reenviarCadastro: "/cadastro/reenviar"', config)
        self.assertIn("cadastroTimeoutMs: 75000", config)
        self.assertIn("authTimeoutMs: 75000", config)
        self.assertIn("startupTimeoutMs: 75000", config)
        self.assertIn("window.reenviarCodigoCadastroApi", api)
        self.assertIn("window.reenviarCodigoCadastro", auth)
        self.assertIn('id="cadastroReenviarCodigo"', html)

    def test_login_invalido_nao_entra_e_limpa_senha(self):
        arquivo = json.dumps(str(FRONTEND / "js" / "auth.js"))
        codigo = f'''
          const fs = require("fs"), vm = require("vm");
          const elementos = {{
            emailInput: {{value:"teste@example.com"}},
            passInput: {{value:"senha-incorreta"}},
            loginBtn: {{disabled:false,textContent:"Entrar no sistema"}}
          }};
          const contexto = {{
            document: {{getElementById:(id)=>elementos[id] || null}},
            toast: (m)=>{{contexto.mensagem=m;}},
            loginApi: async()=>{{throw new Error("E-mail ou senha invalidos.");}},
            localStorage: {{setItem:()=>{{}},removeItem:()=>{{}}}}
          }};
          contexto.window = contexto;
          vm.createContext(contexto);
          vm.runInContext(fs.readFileSync({arquivo}, "utf8"), contexto);
          contexto.loginUsuario().then(()=>console.log(JSON.stringify({{
            senha: elementos.passInput.value,
            mensagem: contexto.mensagem,
            botaoAtivo: !elementos.loginBtn.disabled
          }})));
        '''
        dados = json.loads(executar_node(codigo))
        self.assertEqual(dados["senha"], "")
        self.assertEqual(dados["mensagem"], "E-mail ou senha invalidos.")
        self.assertTrue(dados["botaoAtivo"])

    def test_mes_e_ano_nao_sao_misturados(self):
        arquivo = json.dumps(str(FRONTEND / "js" / "dashboard.js"))
        codigo = f'''
          const fs = require("fs"), vm = require("vm");
          const contexto = {{
            AppState: {{ feedbacks: [
              {{ data: "2025-07-10T10:00:00Z", sentimento: "positivo" }},
              {{ data: "2026-07-10T10:00:00Z", sentimento: "negativo" }},
              {{ data: "data-invalida", sentimento: "positivo" }}
            ], graficos: {{}} }},
            normalizarSentimento: (v) => String(v || "neutro").toLowerCase()
          }};
          contexto.window = contexto;
          vm.createContext(contexto);
          vm.runInContext(fs.readFileSync({arquivo}, "utf8"), contexto);
          const dados = contexto.gerarDadosMensais();
          console.log(JSON.stringify({{
            julho2025: dados.find(x => x.chave === "2025-07"),
            julho2026: dados.find(x => x.chave === "2026-07"),
            chaveInvalida: contexto.obterChaveMes("data-invalida"),
            filtro2025: contexto.resolverChaveComparativoMensal(dados, "2025-07")
          }}));
        '''
        dados = json.loads(executar_node(codigo))
        self.assertEqual(dados["julho2025"]["positivos"], 1)
        self.assertEqual(dados["julho2025"]["negativos"], 0)
        self.assertEqual(dados["julho2026"]["positivos"], 0)
        self.assertEqual(dados["julho2026"]["negativos"], 1)
        self.assertEqual(dados["chaveInvalida"], "")
        self.assertEqual(dados["filtro2025"], "2025-07")

    def test_comparativo_destroi_grafico_anterior(self):
        dashboard = (FRONTEND / "js" / "dashboard.js").read_text(encoding="utf-8")
        inicio = dashboard.index("function renderizarGraficoComparativoMensal")
        fim = dashboard.index("function desenharGraficoMensalFallback", inicio)
        funcao = dashboard[inicio:fim]
        self.assertLess(funcao.index("AppState.graficos.mensal?.destroy()"), funcao.index("new Chart"))
        self.assertIn('chaveSelecionada = "todos"', funcao)
        self.assertIn('dados.find((item) => item.chave === chaveSelecionada)', funcao)

    def test_rotas_visuais_principais_permanecem_disponiveis(self):
        app = (FRONTEND / "js" / "app.js").read_text(encoding="utf-8")
        for rota in ("dashboard", "feedbacks", "historico", "whatsapp"):
            self.assertIn(rota, app)


if __name__ == "__main__":
    unittest.main()
