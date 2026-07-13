function criarIdLocal() {
  if (window.crypto?.randomUUID) return window.crypto.randomUUID();
  return "local-" + Date.now() + "-" + Math.floor(Math.random() * 100000);
}

function salvarSessaoFuncionario(funcionario, empresa, sessao = null) {
  const tokenReal = sessao?.access_token || localStorage.getItem("insightAccessToken");
  if (!funcionario?.id || !funcionario?.email || !tokenReal) {
    throw new Error("Sessao real invalida. Faca login novamente.");
  }

  const dadosFuncionario = {
    id: funcionario.id,
    empresa_id: funcionario.empresa_id,
    nome: funcionario.nome,
    email: funcionario.email,
    cargo: funcionario.cargo || "Funcionario"
  };

  window.AppState.usuarioLogado = dadosFuncionario.email;
  window.AppState.funcionario = dadosFuncionario;
  window.AppState.empresa = empresa;
  window.AppState.sessaoValidada = true;

  localStorage.setItem("usuarioInSight", dadosFuncionario.email);
  localStorage.setItem("funcionarioInSight", JSON.stringify(dadosFuncionario));
  localStorage.setItem("empresaInSight", JSON.stringify(empresa));
  localStorage.setItem("funcionario_id", dadosFuncionario.id);
  localStorage.setItem("empresa_id", dadosFuncionario.empresa_id);
  localStorage.setItem("funcionario_nome", dadosFuncionario.nome);
  localStorage.setItem("funcionario_cargo", dadosFuncionario.cargo || "");

  if (sessao?.access_token) {
    localStorage.setItem("insightAccessToken", sessao.access_token);
    if (sessao.refresh_token) {
      localStorage.setItem("insightRefreshToken", sessao.refresh_token);
    }
    localStorage.setItem("insightTokenExpiresAt", String(sessao.expires_at || ""));
  }
}

window.limparSessaoFuncionario = function () {
  window.AppState.usuarioLogado = "";
  window.AppState.funcionario = null;
  window.AppState.empresa = null;
  window.AppState.sessaoValidada = false;
  window.AppState.feedbacks = [];

  [
    "usuarioInSight",
    "funcionarioInSight",
    "empresaInSight",
    "funcionario_id",
    "empresa_id",
    "funcionario_nome",
    "funcionario_cargo",
    "insightAccessToken",
    "insightRefreshToken",
    "insightTokenExpiresAt",
    "insightDemoSessao",
    "insightDemoUsuarios"
  ].forEach((chave) => localStorage.removeItem(chave));
};

function montarUrlApi(rota, params = {}) {
  const baseUrl = String(window.API_BASE_URL || "").replace(/\/$/, "");
  if (!baseUrl) {
    throw new Error(
      window.API_CONFIG_ERROR || "Configure a URL do backend em frontend/js/config.js."
    );
  }
  const caminho = String(rota || "/").startsWith("/") ? String(rota || "/") : `/${rota}`;
  const url = new URL(`${baseUrl}${caminho}`);

  Object.entries(params).forEach(([chave, valor]) => {
    if (valor !== undefined && valor !== null && valor !== "") {
      url.searchParams.set(chave, valor);
    }
  });

  return url.toString();
}

function detalheApiSeguro(conteudo) {
  const detalhe = conteudo?.detail || conteudo?.erro || conteudo?.message;
  return typeof detalhe === "string" && detalhe.length <= 240 ? detalhe : "";
}

function mensagemErroHttp(resposta, conteudo) {
  const rotaLogin = resposta.url.includes(window.API_CONFIG?.rotas?.login || "/login");
  const rotaCadastro = resposta.url.includes("/cadastro");
  const detalhe = detalheApiSeguro(conteudo);

  if (rotaLogin && [400, 401, 403].includes(resposta.status)) return "E-mail ou senha invalidos.";
  if (resposta.status === 400) return detalhe || "Os dados informados nao puderam ser processados.";
  if (resposta.status === 401) return "Sua sessao expirou. Faca login novamente.";
  if (resposta.status === 403) return detalhe || "Acesso nao autorizado para esta operacao.";
  if (resposta.status === 404) return "Recurso indisponivel no backend.";
  if (resposta.status === 422) return detalhe || "Confira os campos informados e tente novamente.";
  if (resposta.status === 429) return detalhe || "Muitas tentativas. Aguarde um momento e tente novamente.";
  if (rotaCadastro && resposta.status >= 500) {
    return detalhe || "Nao foi possivel concluir o cadastro. Tente novamente em instantes.";
  }
  if (resposta.status >= 500) return "O backend esta temporariamente indisponivel. Tente novamente em instantes.";
  return detalhe || "Nao foi possivel concluir a solicitacao.";
}

async function lerResposta(resposta) {
  const conteudo = await resposta.json().catch(() => null);
  if (!resposta.ok) {
    const erro = new Error(mensagemErroHttp(resposta, conteudo));
    erro.status = resposta.status;
    throw erro;
  }
  return conteudo;
}

function sessaoExpiradaLocalmente() {
  const valor = Number(localStorage.getItem("insightTokenExpiresAt") || 0);
  if (!valor) return false;
  const expiraEmMs = valor > 1000000000000 ? valor : valor * 1000;
  return Date.now() >= expiraEmMs - 30000;
}

async function fetchComTimeout(url, opcoes = {}) {
  const controller = new AbortController();
  const timeoutMs = Number(opcoes.timeoutMs || window.API_CONFIG?.timeoutMs || 15000);
  const timer = window.setTimeout(() => controller.abort(), timeoutMs);
  try {
    const { timeoutMs: _timeoutIgnorado, ...opcoesFetch } = opcoes;
    return await fetch(url, { ...opcoesFetch, signal: controller.signal });
  } catch (erro) {
    if (erro?.name === "AbortError") {
      throw new Error("O backend demorou para responder. Tente novamente.");
    }
    throw new Error("Nao foi possivel conectar ao backend configurado.");
  } finally {
    window.clearTimeout(timer);
  }
}

async function renovarSessaoApi() {
  const refreshToken = localStorage.getItem("insightRefreshToken");
  if (!refreshToken) return false;

  try {
    const resposta = await fetchComTimeout(montarUrlApi(window.API_CONFIG.rotas.refresh), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: refreshToken }),
      timeoutMs: window.API_CONFIG.authTimeoutMs
    });
    const dados = await lerResposta(resposta);
    salvarSessaoFuncionario(dados.funcionario, dados.empresa, dados.sessao);
    return true;
  } catch (erro) {
    window.limparSessaoFuncionario();
    return false;
  }
}

async function requisitarApi(rota, opcoes = {}, repeticao = false) {
  const accessToken = localStorage.getItem("insightAccessToken");
  let resposta;
  try {
    resposta = await fetchComTimeout(montarUrlApi(rota, opcoes.params), {
      method: opcoes.method || "GET",
      headers: {
        "Content-Type": "application/json",
        ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
        ...(opcoes.headers || {})
      },
      body: opcoes.body ? JSON.stringify(opcoes.body) : undefined,
      timeoutMs: opcoes.timeoutMs
    });
  } catch (erro) {
    throw erro instanceof Error ? erro : new Error("Nao foi possivel conectar ao backend configurado.");
  }

  if (resposta.status === 401 && !repeticao && rota !== window.API_CONFIG.rotas.refresh) {
    const renovada = await renovarSessaoApi();
    if (renovada) return requisitarApi(rota, opcoes, true);
  }

  return lerResposta(resposta);
}

async function requisitarApiPublica(rota, corpo, opcoes = {}) {
  const resposta = await fetchComTimeout(montarUrlApi(rota), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(corpo || {}),
    timeoutMs: opcoes.timeoutMs
  });
  return lerResposta(resposta);
}

window.loginApi = async function (credenciais) {
  const email = String(credenciais.email || "").trim().toLowerCase();
  const senha = String(credenciais.senha || "");
  if (!email || !senha) throw new Error("Informe e-mail e senha.");

  const resposta = await requisitarApi(window.API_CONFIG.rotas.login, {
    method: "POST",
    body: { email, senha },
    timeoutMs: window.API_CONFIG.authTimeoutMs
  });
  if (!resposta?.sessao?.access_token) {
    throw new Error("Sessao real nao retornada pelo backend.");
  }
  salvarSessaoFuncionario(resposta.funcionario, resposta.empresa, resposta.sessao);
  return resposta;
};

window.solicitarRecuperacaoSenhaApi = async function (email) {
  return requisitarApiPublica("/auth/recuperar-senha", {
    email: String(email || "").trim().toLowerCase()
  }, {
    timeoutMs: window.API_CONFIG.authTimeoutMs
  });
};

window.redefinirSenhaApi = async function (dados) {
  return requisitarApiPublica("/auth/redefinir-senha", dados, {
    timeoutMs: window.API_CONFIG.authTimeoutMs
  });
};

window.cadastrarFuncionarioApi = async function (dados) {
  return requisitarApiPublica(window.API_CONFIG.rotas.cadastro, dados, {
    timeoutMs: window.API_CONFIG.cadastroTimeoutMs
  });
};

window.reenviarCodigoCadastroApi = async function (dados) {
  return requisitarApiPublica(window.API_CONFIG.rotas.reenviarCadastro, dados, {
    timeoutMs: window.API_CONFIG.cadastroTimeoutMs
  });
};

window.confirmarCadastroFuncionarioApi = async function (dados) {
  return requisitarApiPublica(window.API_CONFIG.rotas.confirmarCadastro, dados, {
    timeoutMs: window.API_CONFIG.cadastroTimeoutMs
  });
};

window.restaurarSessaoApi = async function () {
  if (!localStorage.getItem("insightAccessToken")) {
    window.limparSessaoFuncionario();
    return false;
  }

  try {
    if (sessaoExpiradaLocalmente()) {
      const renovada = await renovarSessaoApi();
      if (!renovada) return false;
    }
    const resposta = await requisitarApi(window.API_CONFIG.rotas.usuarioAtual, {
      timeoutMs: window.API_CONFIG.startupTimeoutMs
    });
    salvarSessaoFuncionario(resposta.funcionario, resposta.empresa);
    return true;
  } catch (erro) {
    window.limparSessaoFuncionario();
    return false;
  }
};

window.logoutApi = async function () {
  window.limparSessaoFuncionario();
  return { mensagem: "Logout realizado." };
};

function normalizarFeedbackApi(item) {
  const analise = item.analise || {};
  const sentimento = item.sentimento || analise.sentimento || "neutro";
  const categoria = item.categoria || analise.categoria || "Atendimento";
  const urgencia = item.urgencia || item.prioridade || analise.urgencia || analise.prioridade || "";
  const resumoIa = item.resumo_ia || item.resumo || analise.resumo_ia || analise.resumo || "";
  const respostaSugerida = item.resposta_sugerida || analise.resposta_sugerida || "";

  return {
    id: item.id,
    empresa_id: item.empresa_id || null,
    nome: item.cliente || item.nome || "Cliente",
    cliente: item.cliente || item.nome || "Cliente",
    telefone: item.telefone || item.telefone_cliente || "",
    telefone_cliente: item.telefone || item.telefone_cliente || "",
    mensagem: item.mensagem || "",
    sentimento,
    status: item.status || "recebida",
    origem: item.origem || "whatsapp",
    canal: item.canal || item.origem || "WhatsApp",
    categoria,
    urgencia: urgencia || (sentimento === "negativo" ? "alta" : "media"),
    prioridade: urgencia || (sentimento === "negativo" ? "alta" : "media"),
    resumo: resumoIa,
    resumo_ia: resumoIa,
    analise_ia: resumoIa,
    resposta_sugerida: respostaSugerida,
    transcricao_audio: item.transcricao_audio || analise.transcricao_audio || "",
    tags: Array.isArray(item.tags) ? item.tags : Array.isArray(analise.tags) ? analise.tags : [],
    emocao: item.emocao || analise.emocao || "",
    cliente_precisa_retorno: Boolean(item.cliente_precisa_retorno ?? analise.cliente_precisa_retorno),
    ia_modelo: item.ia_modelo || analise.ia_modelo || "",
    ia_processado_em: item.ia_processado_em || analise.ia_processado_em || "",
    ia_erro: item.ia_erro || analise.ia_erro || "",
    analise: {
      sentimento,
      categoria,
      urgencia: urgencia || (sentimento === "negativo" ? "alta" : "media"),
      resumo: resumoIa,
      resposta_sugerida: respostaSugerida,
      cliente_precisa_retorno: Boolean(item.cliente_precisa_retorno ?? analise.cliente_precisa_retorno),
      ia_modelo: item.ia_modelo || analise.ia_modelo || "",
      ia_processado_em: item.ia_processado_em || analise.ia_processado_em || "",
      ia_erro: item.ia_erro || analise.ia_erro || ""
    },
    tipo: item.tipo || "texto",
    data: item.data || item.created_at || item.criado_em || ""
  };
}

function feedbackParaMensagem(item) {
  const feedback = normalizarFeedbackApi(item);
  return {
    id: feedback.id,
    nome: feedback.cliente,
    telefone: feedback.telefone,
    mensagem: feedback.mensagem,
    data: feedback.data,
    status: feedback.status,
    canal: feedback.canal,
    sentimento: feedback.sentimento,
    categoria: feedback.categoria,
    prioridade: feedback.prioridade,
    urgencia: feedback.urgencia,
    resumo: feedback.resumo,
    resumo_ia: feedback.resumo_ia,
    resposta_sugerida: feedback.resposta_sugerida,
    ia_modelo: feedback.ia_modelo,
    ia_processado_em: feedback.ia_processado_em,
    ia_erro: feedback.ia_erro,
    transcricao_audio: feedback.transcricao_audio,
    tags: feedback.tags,
    emocao: feedback.emocao,
    tipo: feedback.tipo,
    origem: feedback.origem
  };
}

window.listarFeedbacksApi = async function () {
  const dados = await requisitarApi(window.API_CONFIG.rotas.listarFeedbacks);
  return (Array.isArray(dados) ? dados : []).map(normalizarFeedbackApi);
};

window.listarMensagensApi = async function () {
  const feedbacks = await window.listarFeedbacksApi();
  return feedbacks.map(feedbackParaMensagem);
};

window.salvarFeedbackApi = async function (feedback) {
  const resposta = await requisitarApi(window.API_CONFIG.rotas.salvarFeedback, {
    method: "POST",
    body: {
      cliente: feedback.cliente || feedback.nome,
      telefone: feedback.telefone || feedback.telefone_cliente,
      mensagem: feedback.mensagem,
      sentimento: feedback.sentimento,
      tipo: feedback.tipo || "texto",
      origem: feedback.origem || "formulario"
    }
  });

  return {
    mensagem: resposta.mensagem || "Feedback salvo.",
    analise: resposta.analise || null,
    dados: (resposta.dados || resposta.dados_salvos || []).map((item) =>
      normalizarFeedbackApi({
        ...item,
        analise: resposta.analise || item.analise
      })
    )
  };
};

window.salvarMensagemApi = async function (mensagem) {
  return {
    id: criarIdLocal(),
    data: new Date().toISOString(),
    status: "mensagem registrada",
    ...mensagem
  };
};

window.chamarApi = async function () {
  return requisitarApi("/");
};

window.verificarBackendApi = async function () {
  return requisitarApi(window.API_CONFIG.rotas.health, {
    timeoutMs: window.API_CONFIG.startupTimeoutMs
  });
};

window.salvarSessaoFuncionario = salvarSessaoFuncionario;
window.montarUrlApi = montarUrlApi;
window.mensagemErroHttp = mensagemErroHttp;
window.sessaoExpiradaLocalmente = sessaoExpiradaLocalmente;
window.fetchComTimeout = fetchComTimeout;
window.requisitarApiPublica = requisitarApiPublica;
