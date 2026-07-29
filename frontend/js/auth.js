async function atualizarInterfaceFuncionario() {
  const nome = window.AppState.funcionario?.nome || "Funcionario";
  const cargo = window.AppState.funcionario?.cargo || "Cargo nao informado";
  const inicial = nome.trim().charAt(0).toUpperCase() || "F";

  definirTexto("headerFuncionario", nome);
  definirTexto("headerEmpresa", window.AppState.empresa?.nome || "Empresa nao identificada");
  definirTexto("appFuncionarioNome", nome);
  definirTexto("appFuncionarioCargo", cargo);
  definirTexto("appAvatar", inicial);
}

let cadastroPendente = null;
let cadastroEmAndamento = false;

function emailValido(email) {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(String(email || "").trim());
}

function cnpjValido(cnpj) {
  return String(cnpj || "").replace(/\D/g, "").length === 14;
}

function configurarEmailLembrado() {
  const email = localStorage.getItem("insightEmailLembrado") || "";
  const campo = document.getElementById("emailInput");
  const lembrar = document.getElementById("remember");
  if (campo && email) campo.value = email;
  if (lembrar) lembrar.checked = Boolean(email);
}

function mostrarEtapaConfirmacaoCadastro(email, minutos = 15) {
  const etapaDados = document.getElementById("cadastroDadosEtapa");
  const etapaCodigo = document.getElementById("cadastroConfirmacaoEtapa");
  const botao = document.getElementById("cadastroFuncionarioBtn");
  const emailDestino = document.getElementById("cadastroEmailDestino");
  const expiracao = document.getElementById("cadastroExpiracaoMinutos");

  if (etapaDados) etapaDados.hidden = true;
  if (etapaCodigo) {
    etapaCodigo.hidden = false;
    etapaCodigo.setAttribute("aria-hidden", "false");
  }
  if (emailDestino) emailDestino.textContent = email;
  if (expiracao) expiracao.textContent = String(minutos);
  if (botao) botao.textContent = "Confirmar cadastro";
  document.getElementById("cadastroCodigo")?.focus();
}

window.voltarCadastroDados = function () {
  if (cadastroEmAndamento) return;
  const etapaDados = document.getElementById("cadastroDadosEtapa");
  const etapaCodigo = document.getElementById("cadastroConfirmacaoEtapa");
  const botao = document.getElementById("cadastroFuncionarioBtn");

  if (etapaDados) etapaDados.hidden = false;
  if (etapaCodigo) {
    etapaCodigo.hidden = true;
    etapaCodigo.setAttribute("aria-hidden", "true");
  }
  if (botao) botao.textContent = "Enviar codigo";
  const codigo = document.getElementById("cadastroCodigo");
  if (codigo) codigo.value = "";
  cadastroPendente = null;
};

window.loginUsuario = async function () {
  const email = document.getElementById("emailInput")?.value.trim();
  const senha = document.getElementById("passInput")?.value || "";
  const botao = document.getElementById("loginBtn");

  if (!email || !senha) {
    toast("Informe e-mail e senha.", "err");
    return;
  }
  if (!emailValido(email)) {
    toast("Informe um e-mail valido.", "err");
    return;
  }

  try {
    if (botao) {
      botao.disabled = true;
      botao.textContent = "Entrando...";
    }
    window.mostrarCarregamentoGlobal?.(
      "Validando o acesso. Se o servidor estiver inativo, esta primeira conexao pode levar alguns segundos.",
      "Entrando no InSight"
    );
    const resposta = await window.loginApi({ email, senha });

    if (document.getElementById("remember")?.checked) {
      localStorage.setItem("insightEmailLembrado", email.toLowerCase());
    } else {
      localStorage.removeItem("insightEmailLembrado");
    }
    const senhaCampo = document.getElementById("passInput");
    if (senhaCampo) senhaCampo.value = "";

    await atualizarInterfaceFuncionario();
    await carregarFeedbacks();
    toast(resposta.mensagem || "Login realizado.");
    showPage("app");
    showAppPage("dashboard");
    window.history.replaceState(null, "", "#dashboard");
  } catch (erro) {
    toast(erro.message || "Nao foi possivel fazer login.", "err");
    const senhaCampo = document.getElementById("passInput");
    if (senhaCampo) senhaCampo.value = "";
  } finally {
    window.ocultarCarregamentoGlobal?.();
    if (botao) {
      botao.disabled = false;
      botao.textContent = "Entrar no sistema";
    }
  }
};

window.cadastrarFuncionario = async function () {
  if (cadastroEmAndamento) return;
  const etapaConfirmacaoVisivel =
    !document.getElementById("cadastroConfirmacaoEtapa")?.hidden;

  if (etapaConfirmacaoVisivel) {
    const codigo = document.getElementById("cadastroCodigo")?.value.trim() || "";
    const botao = document.getElementById("cadastroFuncionarioBtn");

    if (!cadastroPendente) {
      toast("Os dados do cadastro foram perdidos. Preencha o formulario novamente.", "err");
      window.voltarCadastroDados();
      return;
    }
    if (!/^\d{6}$/.test(codigo)) {
      toast("Informe o codigo numerico de 6 digitos.", "err");
      return;
    }

    cadastroEmAndamento = true;
    try {
      if (botao) {
        botao.disabled = true;
        botao.textContent = "Confirmando...";
      }
      const resposta = await window.confirmarCadastroFuncionarioApi({
        ...cadastroPendente,
        codigo
      });

      const emailConfirmado = cadastroPendente.email;
      cadastroPendente = null;
      document.getElementById("cadastroFuncionarioForm")?.reset();
      cadastroEmAndamento = false;
      window.voltarCadastroDados();
      const emailLogin = document.getElementById("emailInput");
      if (emailLogin) emailLogin.value = emailConfirmado;
      toast(resposta.mensagem || "Cadastro confirmado com sucesso.");
      showPage("auth");
    } catch (erro) {
      toast(erro.message || "Nao foi possivel confirmar o cadastro.", "err");
    } finally {
      cadastroEmAndamento = false;
      if (botao) {
        botao.disabled = false;
        botao.textContent = document.getElementById("cadastroConfirmacaoEtapa")?.hidden
          ? "Enviar codigo"
          : "Confirmar cadastro";
      }
    }
    return;
  }

  const dados = {
    nome: document.getElementById("cadastroNome")?.value.trim(),
    email: document.getElementById("cadastroEmail")?.value.trim(),
    senha: document.getElementById("cadastroSenha")?.value || "",
    cargo: document.getElementById("cadastroCargo")?.value.trim(),
    cnpj: document.getElementById("cadastroCnpj")?.value.trim(),
    token: document.getElementById("cadastroToken")?.value.trim()
  };

  const botao = document.getElementById("cadastroFuncionarioBtn");

  if (!dados.nome || !dados.email || !dados.senha || !dados.cnpj || !dados.token) {
    toast("Preencha nome, e-mail, senha, CNPJ e token de cadastro.", "err");
    return;
  }

  if (!emailValido(dados.email)) {
    toast("Informe um e-mail valido.", "err");
    return;
  }

  if (!cnpjValido(dados.cnpj)) {
    toast("Informe um CNPJ valido com 14 digitos.", "err");
    return;
  }

  if (dados.senha.length < 8) {
    toast("A senha precisa ter pelo menos 8 caracteres.", "err");
    return;
  }

  cadastroEmAndamento = true;
  try {
    if (botao) {
      botao.disabled = true;
      botao.textContent = "Enviando codigo...";
    }
    const resposta = await window.cadastrarFuncionarioApi(dados);

    cadastroPendente = dados;
    mostrarEtapaConfirmacaoCadastro(
      dados.email,
      resposta.expira_em_minutos || 15
    );
    toast(resposta.mensagem || "Codigo enviado para o e-mail.");
  } catch (erro) {
    toast(erro.message || "Nao foi possivel cadastrar o funcionario.", "err");
  } finally {
    cadastroEmAndamento = false;
    if (botao) {
      botao.disabled = false;
      botao.textContent = cadastroPendente ? "Confirmar cadastro" : "Enviar codigo";
    }
  }
};

window.reenviarCodigoCadastro = async function () {
  if (cadastroEmAndamento) return;
  if (!cadastroPendente) {
    toast("Preencha os dados do cadastro novamente antes de reenviar.", "err");
    window.voltarCadastroDados();
    return;
  }

  const botaoReenvio = document.getElementById("cadastroReenviarCodigo");
  const botaoCadastro = document.getElementById("cadastroFuncionarioBtn");
  cadastroEmAndamento = true;
  try {
    if (botaoReenvio) {
      botaoReenvio.setAttribute("aria-disabled", "true");
      botaoReenvio.textContent = "Reenviando...";
    }
    if (botaoCadastro) botaoCadastro.disabled = true;
    const resposta = await window.reenviarCodigoCadastroApi(cadastroPendente);
    toast(resposta.mensagem || "Novo codigo enviado para o e-mail.");
    document.getElementById("cadastroCodigo")?.focus();
  } catch (erro) {
    toast(erro.message || "Nao foi possivel reenviar o codigo.", "err");
  } finally {
    cadastroEmAndamento = false;
    if (botaoReenvio) {
      botaoReenvio.removeAttribute("aria-disabled");
      botaoReenvio.textContent = "Reenviar codigo";
    }
    if (botaoCadastro) botaoCadastro.disabled = false;
  }
};

window.logoutUsuario = async function () {
  try {
    const resposta = await logoutApi();
    await atualizarInterfaceFuncionario();
    renderizarFeedbacks([]);
    atualizarDashboard();
    showPage("landing");
    const senha = document.getElementById("passInput");
    if (senha) senha.value = "";
    window.history.replaceState(null, "", window.location.pathname + window.location.search);
    toast(resposta.mensagem || "Logout realizado.");
  } catch (erro) {
    toast("Nao foi possivel sair.", "err");
  }
};

window.configurarFormularioLogin = function () {
  const formulario = document.getElementById("loginForm");
  if (!formulario) return;
  if (formulario.dataset.listenerReady === "true") return;
  formulario.dataset.listenerReady = "true";

  formulario.addEventListener("submit", (evento) => {
    evento.preventDefault();
    loginUsuario();
  });
};

window.configurarFormularioCadastro = function () {
  const formulario = document.getElementById("cadastroFuncionarioForm");
  if (!formulario) return;
  if (formulario.dataset.listenerReady === "true") return;
  formulario.dataset.listenerReady = "true";

  formulario.addEventListener("submit", (evento) => {
    evento.preventDefault();
    cadastrarFuncionario();
  });
};

window.atualizarInterfaceFuncionario = atualizarInterfaceFuncionario;
window.emailValido = emailValido;
window.cnpjValido = cnpjValido;
window.configurarEmailLembrado = configurarEmailLembrado;
