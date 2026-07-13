(function () {
  "use strict";

  const MENSAGEM_NEUTRA = "Se o e-mail estiver cadastrado, você receberá as instruções para redefinir sua senha.";
  const MENSAGEM_EXPIRADO = "Este link de recuperação expirou ou já foi utilizado. Solicite um novo link.";
  const MENSAGEM_AUSENTE = "Sessão de recuperação ausente. Solicite um novo link pelo login.";
  let credenciaisRecuperacao = null;
  let redirecionamentoPendente = null;

  function emailValidoRecuperacao(email) {
    return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(String(email || "").trim());
  }

  function validarNovasSenhas(novaSenha, confirmacao) {
    if (String(novaSenha || "").length < 8) {
      return { valido: false, campo: "newPassword", mensagem: "A nova senha precisa ter pelo menos 8 caracteres." };
    }
    if (novaSenha !== confirmacao) {
      return { valido: false, campo: "confirmPassword", mensagem: "As senhas informadas não coincidem." };
    }
    return { valido: true, campo: "", mensagem: "" };
  }

  function interpretarLinkRecuperacao(localizacao) {
    const busca = new URLSearchParams(String(localizacao?.search || ""));
    if (busca.get("solicitar") === "1") return { modo: "solicitar" };

    const fragmento = new URLSearchParams(String(localizacao?.hash || "").replace(/^#/, ""));
    const erroCodigo = fragmento.get("error_code") || fragmento.get("error") || "";
    const erroDescricao = fragmento.get("error_description") || "";
    if (erroCodigo || erroDescricao) {
      const textoErro = `${erroCodigo} ${erroDescricao}`.toLowerCase();
      const expirado = textoErro.includes("expired") || textoErro.includes("otp_expired");
      return { modo: "erro", motivo: expirado ? "expirado" : "invalido" };
    }

    const accessToken = fragmento.get("access_token") || "";
    const refreshToken = fragmento.get("refresh_token") || "";
    const tipo = fragmento.get("type") || "";
    if (accessToken && refreshToken && tipo === "recovery") {
      return {
        modo: "redefinir",
        credenciais: {
          access_token: accessToken,
          refresh_token: refreshToken,
          tipo
        }
      };
    }
    return { modo: "erro", motivo: "ausente" };
  }

  function limparUrlSensivel(localizacao, historico) {
    if (!String(localizacao?.hash || "")) return;
    historico?.replaceState?.(null, "", localizacao.pathname || "/redefinir-senha.html");
  }

  function mostrarStatus(mensagem, tipo = "info") {
    const status = document.getElementById("recoveryStatus");
    if (!status) return;
    status.textContent = mensagem;
    status.className = `recovery-status ${tipo}`;
    status.hidden = false;
    status.focus();
  }

  function mostrarFormulario(id) {
    ["requestRecoveryForm", "resetPasswordForm"].forEach((formId) => {
      const formulario = document.getElementById(formId);
      if (formulario) formulario.hidden = formId !== id;
    });
  }

  function mostrarErroLink(motivo) {
    mostrarFormulario("");
    const mensagem = motivo === "expirado" ? MENSAGEM_EXPIRADO : MENSAGEM_AUSENTE;
    mostrarStatus(mensagem, "error");
    const novoLink = document.getElementById("requestNewLink");
    if (novoLink) novoLink.hidden = false;
  }

  function configurarAlternanciaSenha() {
    document.querySelectorAll("[data-password-target]").forEach((botao) => {
      botao.addEventListener("click", () => {
        const campo = document.getElementById(botao.dataset.passwordTarget || "");
        if (!campo) return;
        const mostrar = campo.type === "password";
        campo.type = mostrar ? "text" : "password";
        botao.textContent = mostrar ? "Ocultar" : "Mostrar";
        botao.setAttribute("aria-pressed", String(mostrar));
        botao.setAttribute("aria-label", `${mostrar ? "Ocultar" : "Mostrar"} senha`);
        campo.focus();
      });
    });
  }

  async function solicitarLink(evento) {
    evento.preventDefault();
    const email = document.getElementById("recoveryEmail");
    const botao = document.getElementById("requestRecoveryBtn");
    const valor = email?.value.trim() || "";
    if (!emailValidoRecuperacao(valor)) {
      mostrarStatus("Informe um e-mail válido.", "error");
      email?.focus();
      return;
    }

    try {
      if (botao) {
        botao.disabled = true;
        botao.textContent = "Enviando...";
      }
      const resposta = await window.solicitarRecuperacaoSenhaApi(valor);
      mostrarStatus(resposta?.mensagem || MENSAGEM_NEUTRA, "success");
      if (botao) botao.textContent = "Link solicitado";
    } catch (erro) {
      mostrarStatus(erro?.message || "Não foi possível solicitar a recuperação agora.", "error");
      if (botao) {
        botao.disabled = false;
        botao.textContent = "Enviar link de recuperação";
      }
    }
  }

  async function redefinirSenha(evento) {
    evento.preventDefault();
    const novaSenha = document.getElementById("newPassword");
    const confirmacao = document.getElementById("confirmPassword");
    const botao = document.getElementById("resetPasswordBtn");
    const validacao = validarNovasSenhas(novaSenha?.value || "", confirmacao?.value || "");
    if (!validacao.valido) {
      mostrarStatus(validacao.mensagem, "error");
      document.getElementById(validacao.campo)?.focus();
      return;
    }
    if (!credenciaisRecuperacao) {
      mostrarErroLink("ausente");
      return;
    }

    try {
      if (botao) {
        botao.disabled = true;
        botao.textContent = "Redefinindo...";
      }
      const resposta = await window.redefinirSenhaApi({
        nova_senha: novaSenha.value,
        confirmar_senha: confirmacao.value,
        ...credenciaisRecuperacao
      });
      credenciaisRecuperacao = null;
      novaSenha.value = "";
      confirmacao.value = "";
      mostrarStatus(resposta?.mensagem || "Senha atualizada com sucesso. Volte ao login.", "success");
      if (botao) botao.textContent = "Senha atualizada";
      redirecionamentoPendente = window.setTimeout(() => {
        window.location.replace("index.html#login");
      }, 2500);
    } catch (erro) {
      mostrarStatus(erro?.message || "Não foi possível redefinir a senha.", "error");
      if (botao) {
        botao.disabled = false;
        botao.textContent = "Redefinir senha";
      }
    }
  }

  function inicializar() {
    const estado = interpretarLinkRecuperacao(window.location);
    limparUrlSensivel(window.location, window.history);
    configurarAlternanciaSenha();
    document.getElementById("requestRecoveryForm")?.addEventListener("submit", solicitarLink);
    document.getElementById("resetPasswordForm")?.addEventListener("submit", redefinirSenha);

    if (estado.modo === "solicitar") {
      mostrarFormulario("requestRecoveryForm");
      document.getElementById("recoveryEmail")?.focus();
      return;
    }
    if (estado.modo === "redefinir") {
      credenciaisRecuperacao = estado.credenciais;
      mostrarFormulario("resetPasswordForm");
      mostrarStatus("Link validado. Informe sua nova senha.", "info");
      document.getElementById("newPassword")?.focus();
      return;
    }
    mostrarErroLink(estado.motivo);
  }

  window.PasswordRecovery = {
    emailValidoRecuperacao,
    validarNovasSenhas,
    interpretarLinkRecuperacao,
    limparUrlSensivel,
    mensagens: {
      neutra: MENSAGEM_NEUTRA,
      expirado: MENSAGEM_EXPIRADO,
      ausente: MENSAGEM_AUSENTE
    },
    cancelarRedirecionamento: () => {
      if (redirecionamentoPendente) window.clearTimeout(redirecionamentoPendente);
    }
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", inicializar);
  } else {
    inicializar();
  }
})();
