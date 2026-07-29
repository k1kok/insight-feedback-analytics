window.showPage = function (pageId) {
  if (pageId === "app" && !window.AppState.sessaoValidada) {
    document.querySelectorAll(".page").forEach((page) => page.classList.remove("active"));
    document.getElementById("auth")?.classList.add("active");
    toast("Faca login para acessar o painel.", "err");
    return;
  }

  document.querySelectorAll(".page").forEach((page) => page.classList.remove("active"));
  document.getElementById(pageId)?.classList.add("active");
};

window.showAppPage = function (pageId) {
  if (!window.AppState.sessaoValidada) {
    window.showPage("auth");
    return;
  }

  document.querySelectorAll("#app .tab-content").forEach((page) => page.classList.remove("active"));
  document.querySelectorAll("#app .tab-btn").forEach((item) => item.classList.remove("active"));

  document.getElementById(`app-${pageId}`)?.classList.add("active");
  document.getElementById(`nav-${pageId}`)?.classList.add("active");
  if (window.location.hash !== `#${pageId}`) {
    window.history.replaceState(null, "", `#${pageId}`);
  }

  animarAbaAtiva(pageId);

  if (pageId === "historico") {
    carregarHistorico();
  }

  if (pageId === "whatsapp") {
    atualizarResumoWhatsApp();
  }

  if (pageId === "dashboard") {
    window.setTimeout(() => {
      atualizarDashboard({ reiniciarGraficos: true });
    }, 120);
  }
};

function animarAbaAtiva(pageId) {
  const container = document.getElementById(`app-${pageId}`);
  if (!container) return;

  container.querySelectorAll(".animate-item").forEach((item, index) => {
    item.style.opacity = "0";
    item.style.transform = "translateY(25px)";
    item.style.transition = "none";

    window.setTimeout(() => {
      item.style.transition = "all 0.5s cubic-bezier(0.25, 0.8, 0.25, 1)";
      item.style.opacity = "1";
      item.style.transform = "translateY(0)";
    }, index * 80);
  });
}

function configurarMenuPainel() {
  const menuBtn = document.getElementById("menu-btn");
  const dropdown = document.getElementById("dropdown");
  const themeBtn = document.getElementById("theme-toggle");

  if (localStorage.getItem("tcc_theme") === "dark") {
    document.body.classList.add("dark-mode");
    if (themeBtn) themeBtn.innerHTML = '<i class="fa-solid fa-sun" aria-hidden="true"></i> Alternar Tema';
  }

  if (menuBtn && menuBtn.dataset.listenerReady !== "true") {
    menuBtn.dataset.listenerReady = "true";
    menuBtn.addEventListener("click", (evento) => {
      evento.stopPropagation();
      dropdown?.classList.toggle("show");
    });
  }

  if (document.body.dataset.menuListenerReady !== "true") {
    document.body.dataset.menuListenerReady = "true";
    document.addEventListener("click", (evento) => {
      if (!dropdown || !menuBtn) return;
      if (!dropdown.contains(evento.target) && evento.target !== menuBtn) {
        dropdown.classList.remove("show");
      }
    });
  }

  if (themeBtn && themeBtn.dataset.listenerReady !== "true") {
    themeBtn.dataset.listenerReady = "true";
    themeBtn.addEventListener("click", () => {
      const dark = document.body.classList.toggle("dark-mode");
      localStorage.setItem("tcc_theme", dark ? "dark" : "light");
      themeBtn.innerHTML = dark
        ? '<i class="fa-solid fa-sun" aria-hidden="true"></i> Alternar Tema'
        : '<i class="fa-solid fa-moon" aria-hidden="true"></i> Alternar Tema';
      atualizarDashboard();
    });
  }
}

function definirStatusServico(id, texto, classe = "") {
  const elemento = document.getElementById(id);
  if (!elemento) return;
  elemento.textContent = texto;
  elemento.className = `integration-status ${classe}`.trim();
}

async function verificarStatusBackend() {
  try {
    const resposta = await window.verificarBackendApi();
    const disponivel = resposta?.ok === true;
    window.AppState.statusServicos.backend = disponivel ? "disponivel" : "indisponivel";
    definirStatusServico(
      "systemBackendStatus",
      disponivel ? "Disponivel" : "Indisponivel",
      disponivel ? "" : "status-error"
    );
    return disponivel;
  } catch (erro) {
    window.AppState.statusServicos.backend = "indisponivel";
    definirStatusServico("systemBackendStatus", "Indisponivel", "status-error");
    return false;
  }
}

window.toast = function (mensagem, tipo = "ok") {
  const container = document.getElementById("toast");
  if (!container) return;

  const item = document.createElement("div");
  item.className = `toast-item ${tipo}`;
  item.textContent = mensagem;
  container.appendChild(item);

  window.setTimeout(() => item.remove(), 3200);
}

window.mostrarCarregamentoGlobal = function (
  mensagem = "O primeiro acesso pode levar alguns segundos enquanto o servidor inicia.",
  titulo = "Conectando ao InSight"
) {
  const overlay = document.getElementById("appLoadingOverlay");
  const tituloElemento = document.getElementById("appLoadingTitle");
  const mensagemElemento = document.getElementById("appLoadingMessage");
  if (!overlay) return;
  if (tituloElemento) tituloElemento.textContent = titulo;
  if (mensagemElemento) mensagemElemento.textContent = mensagem;
  overlay.hidden = false;
  document.body.classList.add("app-loading-active");
};

window.ocultarCarregamentoGlobal = function () {
  document.getElementById("appLoadingOverlay")?.setAttribute("hidden", "");
  document.body.classList.remove("app-loading-active");
};

window.definirTexto = function (id, valor) {
  const elemento = document.getElementById(id);
  if (elemento) elemento.textContent = valor;
};

window.escaparHtml = function (valor) {
  return String(valor ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

window.formatarDataCurta = function (valor) {
  const data = new Date(valor);
  if (Number.isNaN(data.getTime())) return "Data nao informada";

  return new Intl.DateTimeFormat("pt-BR", {
    day: "2-digit",
    month: "2-digit",
    hour: "2-digit",
    minute: "2-digit"
  }).format(data);
}

window.normalizarSentimento = function (sentimento) {
  const valor = String(sentimento || "").toLowerCase();

  if (["positive", "positivo"].includes(valor)) return "positivo";
  if (["negative", "negativo"].includes(valor)) return "negativo";
  return "neutro";
}

window.rotuloSentimento = function (sentimento) {
  return {
    positivo: "Positivo",
    negativo: "Negativo",
    neutro: "Neutro"
  }[sentimento] || "Neutro";
}

window.abrirPaginaPorHash = function () {
  const hash = window.location.hash.replace("#", "");

  if (hash === "login") {
    window.showPage("auth");
    return;
  }

  if (hash === "cadastro") {
    window.showPage("cadastro-funcionario");
    return;
  }

  if (["dashboard", "feedbacks", "historico", "whatsapp"].includes(hash)) {
    if (window.AppState.sessaoValidada) {
      window.showPage("app");
      window.showAppPage(hash);
    } else {
      window.showPage("auth");
      toast("Faca login para acessar o painel.", "err");
    }
  }
}

async function inicializarAplicacao() {
  configurarEmailLembrado();
  configurarFormularioLogin();
  configurarFormularioCadastro();
  configurarFormularioFeedback();
  configurarBuscaHistorico();
  configurarFiltrosDashboard();
  configurarMenuPainel();
  verificarStatusBackend();
  const sessaoLocalPresente = Boolean(localStorage.getItem("insightAccessToken"));
  if (sessaoLocalPresente) {
    mostrarCarregamentoGlobal(
      "Validando sua sessao. Em hospedagens gratuitas, o servidor pode levar um pouco mais para despertar."
    );
  }
  let possuiSessao = false;
  try {
    possuiSessao = await window.restaurarSessaoApi();
  } finally {
    ocultarCarregamentoGlobal();
  }
  if (possuiSessao) {
    await atualizarInterfaceFuncionario();
    await carregarFeedbacks();
  } else {
    renderizarFeedbacks([]);
    atualizarDashboard();
  }

  carregarHistorico();
  atualizarResumoWhatsApp();

  if (possuiSessao && !window.location.hash) {
    window.showPage("app");
    window.showAppPage("dashboard");
  } else {
    window.abrirPaginaPorHash();
  }

  if (document.body.dataset.hashListenerReady !== "true") {
    document.body.dataset.hashListenerReady = "true";
    window.addEventListener("hashchange", window.abrirPaginaPorHash);
  }
}

window.definirStatusServico = definirStatusServico;
window.verificarStatusBackend = verificarStatusBackend;

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", inicializarAplicacao);
} else {
  inicializarAplicacao();
}
