async function carregarMensagens() {
  try {
    AppState.mensagens = await window.listarMensagensApi();
    renderizarMensagensRecentes();
    return AppState.mensagens;
  } catch (erro) {
    toast("Nao foi possivel carregar as mensagens.", "err");
    AppState.mensagens = [];
    return [];
  }
}

async function salvarMensagem(mensagem) {
  const mensagemSalva = await salvarMensagemApi(mensagem);
  AppState.mensagens.unshift(mensagemSalva);
  renderizarMensagensRecentes();
  return mensagemSalva;
}

function renderizarMensagensRecentes() {
  const lista = document.getElementById("waMessagesList");
  if (!lista) return;

  const mensagens = AppState.mensagens.slice(0, 5);

  if (!mensagens.length) {
    lista.innerHTML = '<div class="empty-state">Nenhuma mensagem recebida ainda.</div>';
    return;
  }

  lista.innerHTML = mensagens.map((mensagem) => {
    const sentimento = normalizarSentimento(mensagem.sentimento);

    return `
    <article class="card list-card wa-message-card ${sentimento}">
      <div class="record-top">
        <div class="record-person">
          <div class="record-avatar">${escaparHtml(String(mensagem.nome || "C").charAt(0).toUpperCase())}</div>
          <div>
            <strong>${escaparHtml(mensagem.nome || "Cliente")}</strong>
            <span>${escaparHtml(mensagem.canal || "WhatsApp")} | ${escaparHtml(mensagem.telefone || "Telefone nao informado")}</span>
          </div>
        </div>
        <span class="date">${formatarDataCurta(mensagem.data)}</span>
      </div>
      <div class="record-badges">
        <span class="badge ${classeBadgeSentimento(sentimento)}">${rotuloSentimento(sentimento)}</span>
        <span class="badge badge-gray">${escaparHtml(mensagem.status || "recebida")}</span>
      </div>
      <p class="record-message">${escaparHtml(mensagem.mensagem)}</p>
    </article>
  `;
  }).join("");
}

window.carregarMensagens = carregarMensagens;
window.salvarMensagem = salvarMensagem;
window.renderizarMensagensRecentes = renderizarMensagensRecentes;
