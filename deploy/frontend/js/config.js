// UNICO LOCAL PARA CONFIGURAR O BACKEND.
const LOCAL_API_URL = "http://127.0.0.1:8010";
const PRODUCTION_API_URL = "https://insight-api-6cmo.onrender.com";
const HOSTS_LOCAIS = new Set(["127.0.0.1", "localhost"]);
const EXECUCAO_LOCAL = HOSTS_LOCAIS.has(window.location.hostname);
const URL_PRODUCAO_CONFIGURADA = /^https:\/\/[^\s/]+(?:\/[^\s]*)?$/.test(PRODUCTION_API_URL);

window.API_BASE_URL = EXECUCAO_LOCAL
  ? LOCAL_API_URL
  : URL_PRODUCAO_CONFIGURADA
    ? PRODUCTION_API_URL.replace(/\/$/, "")
    : "";

window.API_CONFIG_ERROR = !EXECUCAO_LOCAL && !URL_PRODUCAO_CONFIGURADA
  ? "URL do backend de producao ainda nao configurada em frontend/js/config.js."
  : "";

window.API_CONFIG = {
  baseUrl: window.API_BASE_URL,
  timeoutMs: 15000,
  startupTimeoutMs: 75000,
  authTimeoutMs: 75000,
  cadastroTimeoutMs: 75000,
  rotas: {
    health: "/health",
    login: "/login",
    cadastro: "/cadastro",
    reenviarCadastro: "/cadastro/reenviar",
    confirmarCadastro: "/cadastro/confirmar",
    refresh: "/refresh",
    usuarioAtual: "/me",
    salvarFeedback: "/feedback",
    listarFeedbacks: "/feedbacks"
  }
};

window.AppState = {
  usuarioLogado: "",
  funcionario: null,
  empresa: null,
  sessaoValidada: false,
  feedbacks: [],
  mensagens: [],
  filtroFeedbackAtual: "todos",
  periodoDashboard: "Hoje",
  mesComparativo: "todos",
  statusServicos: {
    backend: "verificando",
    banco: "aguardando"
  },
  graficos: {
    sentimentos: null,
    semana: null,
    mensal: null
  }
};

var API_CONFIG = window.API_CONFIG;
var AppState = window.AppState;

window.LOCAL_API_URL = LOCAL_API_URL;
window.PRODUCTION_API_URL = PRODUCTION_API_URL;
window.EXECUCAO_LOCAL = EXECUCAO_LOCAL;
