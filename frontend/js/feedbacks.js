const CHAVE_RESPONDIDOS_INSIGHT = "respondidosInsight";
const CHAVE_URGENTES_INSIGHT = "urgentesInsight";

function lerListaLocalInsight(chave) {
  try {
    const dados = JSON.parse(localStorage.getItem(chave) || "[]");
    return Array.isArray(dados) ? dados.map(String) : [];
  } catch (erro) {
    return [];
  }
}

function salvarListaLocalInsight(chave, lista) {
  localStorage.setItem(chave, JSON.stringify([...new Set(lista.map(String))]));
}

function obterIdFeedback(feedback) {
  return String(feedback?.id || feedback?.codigo || feedback?.data || "");
}

function encontrarFeedbackPorId(id) {
  const idNormalizado = String(id || "");
  return AppState.feedbacks.find((feedback) => obterIdFeedback(feedback) === idNormalizado) || null;
}

function feedbackRespondido(feedback) {
  const id = obterIdFeedback(feedback);
  const respondidos = lerListaLocalInsight(CHAVE_RESPONDIDOS_INSIGHT);
  return respondidos.includes(id) || normalizarStatusFeedback(feedback?.status) === "respondido";
}

function feedbackUrgente(feedback) {
  const id = obterIdFeedback(feedback);
  return lerListaLocalInsight(CHAVE_URGENTES_INSIGHT).includes(id);
}

function carregarFeedbacksAtivos() {
  return AppState.feedbacks.filter((feedback) => !feedbackRespondido(feedback));
}

function carregarFeedbacksRespondidos() {
  return AppState.feedbacks.filter(feedbackRespondido);
}

function carregarFeedbacksUrgentes() {
  return AppState.feedbacks.filter(feedbackUrgente);
}

function resumoAnaliseFeedback(feedback) {
  const analise = feedback?.analise || {};
  return (
    feedback?.analise_ia ||
    feedback?.resumo_ia ||
    feedback?.resumo ||
    analise.resumo_ia ||
    analise.resumo ||
    ""
  );
}

function respostaSugeridaFeedback(feedback) {
  const analise = feedback?.analise || {};
  return feedback?.resposta_sugerida || analise.resposta_sugerida || "";
}

function modeloIaFeedback(feedback) {
  const analise = feedback?.analise || {};
  return feedback?.ia_modelo || analise.ia_modelo || "";
}

function normalizarTelefoneWhatsApp(telefone) {
  let numeros = String(telefone || "").replace(/\D/g, "");
  if (numeros.length === 10 || numeros.length === 11) numeros = `55${numeros}`;
  return numeros.length >= 12 && numeros.length <= 15 ? numeros : "";
}

function criarLinkWhatsApp(telefone, mensagem = "") {
  const numeros = normalizarTelefoneWhatsApp(telefone);
  if (!numeros) return "";
  const texto = String(mensagem || "").trim();
  return texto
    ? `https://wa.me/${numeros}?text=${encodeURIComponent(texto)}`
    : `https://wa.me/${numeros}`;
}

function responderFeedbackWhatsApp(idCodificado) {
  const id = decodeURIComponent(String(idCodificado || ""));
  const feedback = encontrarFeedbackPorId(id);
  const link = criarLinkWhatsApp(
    feedback?.telefone_cliente || feedback?.telefone,
    respostaSugeridaFeedback(feedback)
  );
  if (!feedback || !link) {
    toast("Telefone do cliente nao informado ou invalido.", "err");
    return false;
  }
  const novaAba = window.open(link, "_blank", "noopener,noreferrer");
  if (novaAba) novaAba.opener = null;
  return true;
}

function tagsFeedback(feedback) {
  const tags = Array.isArray(feedback?.tags) ? feedback.tags : [];
  return tags.map((tag) => String(tag || "").trim()).filter(Boolean).slice(0, 8);
}

function renderizarFeedbacks(feedbacks = filtrarFeedbacksPorSentimento(AppState.filtroFeedbackAtual)) {
  const lista = document.getElementById("feedback-list") || document.getElementById("fbList");
  if (!lista) return;

  const ativos = carregarFeedbacksAtivos();
  definirTexto("fbTotal", ativos.length);
  definirTexto("fbBadge", ativos.length);
  definirTexto("filterCount", `${feedbacks.length} exibido(s)`);
  definirTexto("feedback-count", `${feedbacks.length} exibido(s)`);

  if (!feedbacks.length) {
    lista.innerHTML = '<div class="empty-state">Nenhum feedback encontrado.</div>';
    return;
  }

  lista.innerHTML = feedbacks.map((feedback) => {
    const sentimento = normalizarSentimento(feedback.sentimento);
    const telefone = limparTelefoneFeedback(feedback.telefone_cliente || feedback.telefone || "");
    const cliente = feedback.nome || feedback.cliente || "Cliente";
    const status = normalizarStatusFeedback(feedback.status);
    const canal = feedback.canal || feedback.origem || "WhatsApp";
    const categoria = feedback.categoria || "Atendimento";
    const prioridade = feedback.prioridade || (sentimento === "negativo" ? "alta" : "media");
    const idSeguro = encodeURIComponent(obterIdFeedback(feedback));
    const urgente = feedbackUrgente(feedback);
    const resumoIa = resumoAnaliseFeedback(feedback);
    const modeloIa = modeloIaFeedback(feedback);
    const tipo = String(feedback.tipo || "texto").toLowerCase();
    const fallback = String(modeloIa).toLowerCase() === "fallback" || Boolean(feedback.ia_erro);
    const linkWhatsApp = criarLinkWhatsApp(telefone);
    const blocoIa = resumoIa
      ? `
        <div class="record-ai-summary">
          <span>Analise da IA${modeloIa ? ` | ${escaparHtml(modeloIa)}` : ""}</span>
          <p>${escaparHtml(resumoIa)}</p>
        </div>
      `
      : "";

    return `
      <article class="card list-card feedback-item ${sentimento}" data-type="${sentimento}">
        <div class="record-top">
          <div class="record-person">
            <div class="record-avatar">${escaparHtml(cliente.charAt(0).toUpperCase() || "C")}</div>
            <div>
              <strong>${escaparHtml(cliente)}</strong>
              <span>${escaparHtml(canal)} | ${escaparHtml(formatarTelefoneCurto(telefone))}</span>
            </div>
          </div>
          <span class="date"><i class="fa-regular fa-clock" aria-hidden="true"></i> ${formatarDataCurta(feedback.data)}</span>
        </div>
        <div class="record-badges">
          <span class="badge ${classeBadgeSentimento(sentimento)}">${rotuloSentimento(sentimento)}</span>
          <span class="badge ${classeBadgeStatus(status)}">${rotuloStatus(status)}</span>
          <span class="badge badge-gray">${escaparHtml(categoria)}</span>
          <span class="badge badge-gray">${tipo === "audio" ? "Audio" : "Texto"}</span>
          ${fallback ? '<span class="badge badge-blue">Fallback da IA</span>' : ""}
          <span class="priority priority-${escaparHtml(prioridade)}">${escaparHtml(rotuloPrioridade(prioridade))}</span>
          ${urgente ? '<span class="badge badge-urgent">Urgente fixado</span>' : ""}
        </div>
        <p class="record-message">${escaparHtml(feedback.mensagem || "Mensagem nao informada.")}</p>
        ${blocoIa}
        <div class="record-footer">
          <span class="fb-source"><i class="fa-solid fa-signal" aria-hidden="true"></i> ${escaparHtml(feedback.origem || "feedbacks")}</span>
          <div class="feedback-acoes">
            <button class="btn-secondary" type="button" onclick="abrirDetalhesFeedback('${idSeguro}')">Analise da IA</button>
            <button class="btn-primary compact" type="button" ${linkWhatsApp ? "" : "disabled aria-disabled=\"true\""} onclick="responderFeedbackWhatsApp('${idSeguro}')">Responder</button>
          </div>
        </div>
      </article>
    `;
  }).join("");
}

function classeBadgeSentimento(sentimento) {
  return {
    positivo: "badge-light-green",
    negativo: "badge-red",
    neutro: "badge-orange"
  }[sentimento] || "badge-gray";
}

function formatarDataCompleta(valor) {
  const data = new Date(valor);
  if (Number.isNaN(data.getTime())) return "Data nao informada";

  return new Intl.DateTimeFormat("pt-BR", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit"
  }).format(data);
}

function limparTelefoneFeedback(telefone) {
  return String(telefone || "").replace(/\D/g, "");
}

function formatarTelefoneCurto(telefone) {
  if (!telefone) return "telefone nao informado";
  const ultimos = String(telefone).slice(-4);
  return `final ${ultimos}`;
}

function normalizarStatusFeedback(status) {
  const valor = String(status || "").toLowerCase();
  if (valor.includes("respond")) return "respondido";
  if (valor.includes("anal")) return "em-analise";
  return "pendente";
}

function rotuloStatus(status) {
  return {
    "respondido": "Respondido",
    "em-analise": "Em analise",
    "pendente": "Pendente"
  }[status] || "Pendente";
}

function classeBadgeStatus(status) {
  return {
    "respondido": "badge-light-green",
    "em-analise": "badge-blue",
    "pendente": "badge-red"
  }[status] || "badge-gray";
}

function rotuloPrioridade(prioridade) {
  return {
    alta: "Prioridade alta",
    media: "Prioridade media",
    baixa: "Prioridade baixa"
  }[String(prioridade || "").toLowerCase()] || "Prioridade media";
}

function filtrarFeedbacks(sentimento, botao) {
  AppState.filtroFeedbackAtual = sentimento;

  document.querySelectorAll(".filter-btn").forEach((item) => item.classList.remove("active"));
  botao?.classList.add("active");

  renderizarFeedbacks(filtrarFeedbacksPorSentimento(sentimento));
}

function filtrarFeedbacksPorSentimento(sentimento) {
  const feedbacksAtivos = carregarFeedbacksAtivos();
  if (sentimento === "todos") {
    return feedbacksAtivos;
  }

  return feedbacksAtivos.filter((feedback) => normalizarSentimento(feedback.sentimento) === sentimento);
}

function montarHtmlDetalhesFeedback(feedback) {
  const id = obterIdFeedback(feedback);
  const sentimento = normalizarSentimento(feedback.sentimento);
  const cliente = feedback.nome || feedback.cliente || "Cliente";
  const telefoneOriginal = feedback.telefone_cliente || feedback.telefone || "";
  const telefone = limparTelefoneFeedback(telefoneOriginal) || "Nao informado";
  const canal = feedback.canal || feedback.origem || "WhatsApp";
  const categoria = feedback.categoria || "Atendimento";
  const prioridade = feedback.prioridade || (sentimento === "negativo" ? "alta" : "media");
  const status = feedbackRespondido(feedback) ? "respondido" : normalizarStatusFeedback(feedback.status);
  const ia = resumoAnaliseFeedback(feedback) || "Analise da IA ainda nao disponivel para este registro.";
  const respostaSugerida = respostaSugeridaFeedback(feedback);
  const modeloIa = modeloIaFeedback(feedback);
  const erroIa = feedback.ia_erro || feedback.analise?.ia_erro || "";
  const fallback = String(modeloIa).toLowerCase() === "fallback" || Boolean(erroIa);
  const transcricao = String(feedback.transcricao_audio || "").trim();
  const tags = tagsFeedback(feedback);
  const tipo = String(feedback.tipo || "texto").toLowerCase();
  const linkWhatsApp = criarLinkWhatsApp(telefoneOriginal);
  const urgente = feedbackUrgente(feedback);

  return `
    <div class="modal-card feedback-modal-card" role="dialog" aria-modal="true" aria-labelledby="feedbackModalTitle">
      <button class="modal-close" type="button" onclick="fecharModalFeedback()" aria-label="Fechar">x</button>
      <div class="modal-header-block">
        <span class="eyebrow">Detalhes do feedback</span>
        <h3 id="feedbackModalTitle">${escaparHtml(cliente)}</h3>
        <p>${escaparHtml(canal)} | ${escaparHtml(telefone)}</p>
      </div>

      <div class="modal-badges">
        <span class="badge ${classeBadgeSentimento(sentimento)}">${rotuloSentimento(sentimento)}</span>
        <span class="badge ${classeBadgeStatus(status)}">${rotuloStatus(status)}</span>
        <span class="badge badge-gray">${escaparHtml(categoria)}</span>
        <span class="priority priority-${escaparHtml(prioridade)}">${escaparHtml(rotuloPrioridade(prioridade))}</span>
        ${urgente ? '<span class="badge badge-urgent">Urgente fixado</span>' : ""}
      </div>

      <div class="modal-detail-grid">
        <div>
          <span>Data de recebimento</span>
          <strong>${formatarDataCompleta(feedback.data)}</strong>
        </div>
        <div>
          <span>Origem</span>
          <strong>${escaparHtml(feedback.origem || canal)}</strong>
        </div>
        <div>
          <span>Tipo</span>
          <strong>${tipo === "audio" ? "Audio" : "Texto"}</strong>
        </div>
        <div>
          <span>Telefone</span>
          <strong>${escaparHtml(telefone)}</strong>
        </div>
      </div>

      <section class="modal-section">
        <h4>Mensagem completa</h4>
        <p>${escaparHtml(feedback.mensagem || "Mensagem nao informada.")}</p>
      </section>

      ${tipo === "audio" ? `
        <section class="modal-section">
          <h4>Transcricao do audio</h4>
          <p>${escaparHtml(transcricao || "Sem transcricao disponivel.")}</p>
        </section>
      ` : ""}

      <section class="modal-section ai-section">
        <h4>Analise da IA</h4>
        <p>${escaparHtml(ia)}</p>
        ${tags.length ? `<p class="modal-meta">Tags: ${tags.map(escaparHtml).join(", ")}</p>` : ""}
        ${modeloIa ? `<p class="modal-meta">Modelo: ${escaparHtml(modeloIa)}</p>` : ""}
        ${fallback ? '<p class="modal-meta">Analise simplificada por fallback; o Gemini nao concluiu este registro.</p>' : ""}
      </section>

      ${respostaSugerida ? `
        <section class="modal-section ai-section">
          <h4>Mensagem sugerida</h4>
          <p>${escaparHtml(respostaSugerida)}</p>
        </section>
      ` : ""}

      <div class="modal-actions">
        <button class="btn-primary" type="button" ${linkWhatsApp ? "" : "disabled aria-disabled=\"true\""} onclick="responderFeedbackWhatsApp('${encodeURIComponent(id)}')">Responder</button>
        <button class="btn-primary" type="button" onclick="marcarComoRespondido('${encodeURIComponent(id)}')">Marcar como respondido</button>
        <button class="btn-warning" type="button" onclick="${urgente ? `removerFeedbackUrgente('${encodeURIComponent(id)}', true)` : `fixarComoUrgente('${encodeURIComponent(id)}')`}">${urgente ? "Remover dos urgentes" : "Fixar como urgente"}</button>
        <button class="btn-secondary" type="button" onclick="fecharModalFeedback()">Fechar</button>
      </div>
    </div>
  `;
}

function abrirDetalhesFeedback(idCodificado) {
  const id = decodeURIComponent(String(idCodificado || ""));
  const feedback = encontrarFeedbackPorId(id);
  if (!feedback) {
    toast("Feedback nao encontrado.", "err");
    return;
  }

  let overlay = document.getElementById("feedbackModalOverlay");
  if (!overlay) {
    overlay = document.createElement("div");
    overlay.id = "feedbackModalOverlay";
    overlay.className = "modal-overlay";
    overlay.addEventListener("click", (evento) => {
      if (evento.target === overlay) fecharModalFeedback();
    });
    (document.getElementById("app") || document.body).appendChild(overlay);
  }

  overlay.innerHTML = montarHtmlDetalhesFeedback(feedback);
  overlay.classList.add("show");
  document.body.classList.add("modal-open");
}

function fecharModalFeedback() {
  const overlay = document.getElementById("feedbackModalOverlay");
  overlay?.classList.remove("show");
  document.body.classList.remove("modal-open");
}

function marcarComoRespondido(idCodificado) {
  const id = decodeURIComponent(String(idCodificado || ""));
  const feedback = encontrarFeedbackPorId(id);
  if (!feedback) {
    toast("Feedback nao encontrado.", "err");
    return;
  }

  const respondidos = lerListaLocalInsight(CHAVE_RESPONDIDOS_INSIGHT);
  salvarListaLocalInsight(CHAVE_RESPONDIDOS_INSIGHT, [...respondidos, id]);
  feedback.status = "respondido";

  fecharModalFeedback();
  renderizarFeedbacks();
  carregarHistorico();
  renderizarFeedbacksUrgentes();
  atualizarDashboard();
  toast("Feedback movido para o historico.");
}

function fixarComoUrgente(idCodificado) {
  const id = decodeURIComponent(String(idCodificado || ""));
  const feedback = encontrarFeedbackPorId(id);
  if (!feedback) {
    toast("Feedback nao encontrado.", "err");
    return;
  }

  const urgentes = lerListaLocalInsight(CHAVE_URGENTES_INSIGHT);
  const jaFixado = urgentes.includes(id);
  if (jaFixado) {
    removerFeedbackUrgente(encodeURIComponent(id), true);
    return;
  }

  salvarListaLocalInsight(CHAVE_URGENTES_INSIGHT, [...urgentes, id]);

  abrirDetalhesFeedback(encodeURIComponent(id));
  renderizarFeedbacks();
  renderizarFeedbacksUrgentes();
  atualizarResumoWhatsApp();
  toast("Feedback fixado como urgente.");
}

function removerFeedbackUrgente(idCodificado, manterModal = false) {
  const id = decodeURIComponent(String(idCodificado || ""));
  const feedback = encontrarFeedbackPorId(id);
  if (!feedback) {
    toast("Feedback nao encontrado.", "err");
    return;
  }

  const urgentes = lerListaLocalInsight(CHAVE_URGENTES_INSIGHT);
  salvarListaLocalInsight(CHAVE_URGENTES_INSIGHT, urgentes.filter((item) => item !== id));

  renderizarFeedbacks();
  renderizarFeedbacksUrgentes();
  atualizarResumoWhatsApp();

  if (manterModal) {
    abrirDetalhesFeedback(encodeURIComponent(id));
  }

  toast("Feedback removido dos urgentes.");
}

async function enviarFeedback() {
  const nome = document.getElementById("feedbackNome")?.value.trim();
  const mensagem = document.getElementById("feedbackMensagem")?.value.trim();
  const sentimento = document.getElementById("feedbackSentimento")?.value || "neutro";

  if (!nome || !mensagem) {
    toast("Preencha nome e mensagem.", "err");
    return;
  }

  try {
    const resposta = await salvarFeedbackApi({ nome, mensagem, sentimento });
    const feedbackSalvo = resposta.dados?.[0];
    if (!feedbackSalvo) throw new Error("O backend nao confirmou o feedback salvo.");

    AppState.feedbacks = [feedbackSalvo, ...AppState.feedbacks.filter((feedback) => feedback.id !== feedbackSalvo.id)];
    await salvarMensagem({
      nome,
      telefone: feedbackSalvo.telefone || "Telefone nao informado",
      mensagem,
      status: "feedback salvo"
    });

    document.getElementById("feedbackForm")?.reset();
    renderizarFeedbacks();
    atualizarDashboard();
    atualizarResumoWhatsApp();
    carregarHistorico();
    toast(resposta.mensagem || "Feedback salvo.");
  } catch (erro) {
    toast("Nao foi possivel salvar o feedback.", "err");
  }
}

function configurarFormularioFeedback() {
  const formulario = document.getElementById("feedbackForm");
  if (!formulario) return;
  if (formulario.dataset.listenerReady === "true") return;
  formulario.dataset.listenerReady = "true";

  formulario.addEventListener("submit", (evento) => {
    evento.preventDefault();
    enviarFeedback();
  });
}

window.renderizarFeedbacks = renderizarFeedbacks;
window.filtrarFeedbacks = filtrarFeedbacks;
window.filtrarFeedbacksPorSentimento = filtrarFeedbacksPorSentimento;
window.enviarFeedback = enviarFeedback;
window.configurarFormularioFeedback = configurarFormularioFeedback;
window.obterIdFeedback = obterIdFeedback;
window.encontrarFeedbackPorId = encontrarFeedbackPorId;
window.feedbackRespondido = feedbackRespondido;
window.feedbackUrgente = feedbackUrgente;
window.carregarFeedbacksAtivos = carregarFeedbacksAtivos;
window.carregarFeedbacksRespondidos = carregarFeedbacksRespondidos;
window.carregarFeedbacksUrgentes = carregarFeedbacksUrgentes;
window.abrirDetalhesFeedback = abrirDetalhesFeedback;
window.fecharModalFeedback = fecharModalFeedback;
window.marcarComoRespondido = marcarComoRespondido;
window.fixarComoUrgente = fixarComoUrgente;
window.removerFeedbackUrgente = removerFeedbackUrgente;
window.normalizarTelefoneWhatsApp = normalizarTelefoneWhatsApp;
window.criarLinkWhatsApp = criarLinkWhatsApp;
window.responderFeedbackWhatsApp = responderFeedbackWhatsApp;
window.tagsFeedback = tagsFeedback;
