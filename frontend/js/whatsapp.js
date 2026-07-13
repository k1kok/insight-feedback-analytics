const CHAVE_IDEIAS_URGENTES_INSIGHT = "ideiasUrgentesInsight";

function atualizarResumoWhatsApp() {
  const hoje = new Date().toISOString().slice(0, 10);
  const mensagensHoje = AppState.mensagens.filter((mensagem) => String(mensagem.data || "").startsWith(hoje)).length;
  const urgentes = typeof carregarFeedbacksUrgentes === "function" ? carregarFeedbacksUrgentes().length : 0;

  definirTexto("waMsgsToday", mensagensHoje);
  definirTexto("waMsgsTotal", urgentes);
  definirTexto("waMsgsChange", "Recebidas hoje");
  definirTexto("waDeviceName", "Urgentes fixados");
  renderizarFeedbacksUrgentes();
  renderizarIdeiasUrgentes();
}

function renderizarFeedbacksUrgentes() {
  const lista = document.getElementById("waUrgentList");
  if (!lista) return;

  const feedbacks = typeof carregarFeedbacksUrgentes === "function" ? carregarFeedbacksUrgentes() : [];

  if (!feedbacks.length) {
    lista.innerHTML = '<div class="empty-state">Nenhum feedback urgente fixado.</div>';
    return;
  }

  lista.innerHTML = feedbacks.map((feedback) => {
    const sentimento = normalizarSentimento(feedback.sentimento);
    const cliente = feedback.nome || feedback.cliente || "Cliente";
    const idSeguro = typeof obterIdFeedback === "function" ? encodeURIComponent(obterIdFeedback(feedback)) : "";
    const mensagem = String(feedback.mensagem || "");

    return `
      <article class="card list-card wa-message-card urgent-card ${sentimento}">
        <div class="record-top">
          <div class="record-person">
            <div class="record-avatar">${escaparHtml(cliente.charAt(0).toUpperCase() || "C")}</div>
            <div>
              <strong>${escaparHtml(cliente)}</strong>
              <span>${escaparHtml(feedback.canal || feedback.origem || "WhatsApp")}</span>
            </div>
          </div>
          <span class="date">${formatarDataCurta(feedback.data)}</span>
        </div>
        <div class="record-badges">
          <span class="badge badge-urgent">Urgente</span>
          <span class="badge ${classeBadgeSentimento(sentimento)}">${rotuloSentimento(sentimento)}</span>
        </div>
        <p class="record-message">${escaparHtml(mensagem.slice(0, 130))}${mensagem.length > 130 ? "..." : ""}</p>
        <div class="record-footer">
          <span class="fb-source"><i class="fa-solid fa-triangle-exclamation" aria-hidden="true"></i> Acompanhamento prioritario</span>
          <div class="feedback-acoes">
            <button class="btn-secondary" type="button" onclick="abrirDetalhesFeedback('${idSeguro}')">Ver detalhes</button>
            <button class="btn-warning compact" type="button" onclick="removerFeedbackUrgente('${idSeguro}')">Remover</button>
          </div>
        </div>
      </article>
    `;
  }).join("");
}

function lerIdeiasUrgentes() {
  try {
    const ideias = JSON.parse(localStorage.getItem(CHAVE_IDEIAS_URGENTES_INSIGHT) || "[]");
    return Array.isArray(ideias) ? ideias : [];
  } catch (erro) {
    return [];
  }
}

function salvarIdeiasUrgentes(ideias) {
  localStorage.setItem(CHAVE_IDEIAS_URGENTES_INSIGHT, JSON.stringify(ideias));
}

function salvarIdeiaUrgente() {
  const campo = document.getElementById("urgentIdeaText");
  const texto = campo?.value.trim() || "";

  if (!texto) {
    toast("Digite uma ideia antes de salvar.", "err");
    return;
  }

  const ideia = {
    id: "ideia-" + Date.now(),
    texto,
    data: new Date().toISOString()
  };

  salvarIdeiasUrgentes([ideia, ...lerIdeiasUrgentes()]);
  campo.value = "";
  renderizarIdeiasUrgentes();
  toast("Ideia salva no bloco de notas.");
}

function limparCampoIdeiaUrgente() {
  const campo = document.getElementById("urgentIdeaText");
  if (campo) campo.value = "";
}

function removerIdeiaUrgente(id) {
  salvarIdeiasUrgentes(lerIdeiasUrgentes().filter((ideia) => ideia.id !== id));
  renderizarIdeiasUrgentes();
  toast("Ideia removida.");
}

function renderizarIdeiasUrgentes() {
  const lista = document.getElementById("urgentIdeasList");
  if (!lista) return;

  const ideias = lerIdeiasUrgentes();
  if (!ideias.length) {
    lista.innerHTML = '<div class="empty-state">Nenhuma ideia salva ainda.</div>';
    return;
  }

  lista.innerHTML = ideias.map((ideia) => `
    <article class="idea-card">
      <div>
        <strong>${formatarDataCurta(ideia.data)}</strong>
        <p>${escaparHtml(ideia.texto)}</p>
      </div>
      <button class="btn-secondary compact" type="button" onclick="removerIdeiaUrgente('${escaparHtml(ideia.id)}')">Remover</button>
    </article>
  `).join("");
}

window.atualizarResumoWhatsApp = atualizarResumoWhatsApp;
window.renderizarFeedbacksUrgentes = renderizarFeedbacksUrgentes;
window.salvarIdeiaUrgente = salvarIdeiaUrgente;
window.limparCampoIdeiaUrgente = limparCampoIdeiaUrgente;
window.removerIdeiaUrgente = removerIdeiaUrgente;
window.renderizarIdeiasUrgentes = renderizarIdeiasUrgentes;
