function carregarHistorico() {
  const termo = document.getElementById("historySearch")?.value.trim().toLowerCase() || "";
  const lista = document.getElementById("historico-list") || document.getElementById("historyList");
  if (!lista) return;

  const origem = typeof carregarFeedbacksRespondidos === "function"
    ? carregarFeedbacksRespondidos()
    : AppState.mensagens.filter((mensagem) => String(mensagem.status || "").toLowerCase().includes("respond"));

  const mensagens = origem.filter((mensagem) => {
    const textoBusca = `${mensagem.nome || mensagem.cliente || ""} ${mensagem.telefone || mensagem.telefone_cliente || ""} ${mensagem.mensagem || ""} ${mensagem.canal || ""} ${mensagem.status || ""} ${mensagem.categoria || ""} ${mensagem.prioridade || ""}`.toLowerCase();
    return textoBusca.includes(termo);
  });

  definirTexto("historico-count", `${mensagens.length} exibido(s)`);

  if (!mensagens.length) {
    lista.innerHTML = '<div class="empty-state">Nenhuma mensagem encontrada.</div>';
    return;
  }

  lista.innerHTML = mensagens.map((mensagem) => {
    const sentimento = normalizarSentimento(mensagem.sentimento);
    const idSeguro = typeof obterIdFeedback === "function" ? encodeURIComponent(obterIdFeedback(mensagem)) : "";
    const cliente = mensagem.nome || mensagem.cliente || "Cliente";
    const telefone = mensagem.telefone || mensagem.telefone_cliente || "Telefone nao informado";

    return `
    <article class="card list-card history-item ${sentimento}">
      <div class="record-top">
        <div class="record-person">
          <div class="record-avatar">${escaparHtml(String(cliente || "C").charAt(0).toUpperCase())}</div>
          <div>
            <strong>${escaparHtml(cliente)}</strong>
            <span>${escaparHtml(telefone)}</span>
          </div>
        </div>
        <span class="date"><i class="fa-regular fa-calendar" aria-hidden="true"></i> ${formatarDataCurta(mensagem.data)}</span>
      </div>
      <div class="record-badges">
        <span class="badge ${classeBadgeSentimento(sentimento)}">${rotuloSentimento(sentimento)}</span>
        <span class="badge badge-blue">Respondido</span>
        <span class="badge badge-gray">${escaparHtml(mensagem.canal || "WhatsApp")}</span>
        <span class="badge badge-gray">${escaparHtml(mensagem.categoria || "Atendimento")}</span>
      </div>
      <p class="record-message">${escaparHtml(String(mensagem.mensagem || "").slice(0, 150))}${String(mensagem.mensagem || "").length > 150 ? "..." : ""}</p>
      <div class="record-footer">
        <span class="fb-source"><i class="fa-solid fa-check" aria-hidden="true"></i> Status Respondido</span>
        ${idSeguro ? `<button class="btn-secondary" type="button" onclick="abrirDetalhesFeedback('${idSeguro}')">Analise da IA</button>` : ""}
      </div>
    </article>
  `;
  }).join("");
}

function configurarBuscaHistorico() {
  const busca = document.getElementById("historySearch");
  if (!busca) return;
  if (busca.dataset.listenerReady === "true") return;
  busca.dataset.listenerReady = "true";

  busca.addEventListener("input", carregarHistorico);
}

window.carregarHistorico = carregarHistorico;
window.configurarBuscaHistorico = configurarBuscaHistorico;
