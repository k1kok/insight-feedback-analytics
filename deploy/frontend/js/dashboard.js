async function carregarFeedbacks() {
  try {
    AppState.feedbacks = await listarFeedbacksApi();
    AppState.mensagens = AppState.feedbacks.map((feedback) => ({
      id: feedback.id,
      nome: feedback.cliente || feedback.nome || "Cliente",
      telefone: feedback.telefone || feedback.telefone_cliente || "",
      mensagem: feedback.mensagem || "",
      data: feedback.data,
      status: feedback.status || "recebida",
      canal: feedback.canal || feedback.origem || "WhatsApp",
      sentimento: feedback.sentimento || "neutro",
      categoria: feedback.categoria || "Atendimento",
      prioridade: feedback.prioridade || "media",
      tipo: feedback.tipo || "texto",
      origem: feedback.origem || "whatsapp",
      transcricao_audio: feedback.transcricao_audio || "",
      tags: Array.isArray(feedback.tags) ? feedback.tags : [],
      ia_modelo: feedback.ia_modelo || "",
      ia_erro: feedback.ia_erro || ""
    }));
    renderizarFeedbacks();
    renderizarMensagensRecentes();
    atualizarDashboard();
    atualizarResumoWhatsApp();
    AppState.statusServicos.banco = "conectado";
    definirStatusServico("systemDatabaseStatus", "Conectado");
    return AppState.feedbacks;
  } catch (erro) {
    toast("Nao foi possivel carregar os feedbacks.", "err");
    AppState.statusServicos.banco = "indisponivel";
    definirStatusServico("systemDatabaseStatus", "Indisponivel", "status-error");
    return [];
  }
}

function atualizarDashboard(opcoes = {}) {
  const feedbacksPeriodo = obterFeedbacksPeriodoDashboard();
  const total = feedbacksPeriodo.length;
  const positivos = contarPorSentimento("positivo", feedbacksPeriodo);
  const negativos = contarPorSentimento("negativo", feedbacksPeriodo);
  const neutros = contarPorSentimento("neutro", feedbacksPeriodo);
  const percentualPositivo = total ? Math.round((positivos / total) * 100) : 0;
  const percentualNegativo = total ? Math.round((negativos / total) * 100) : 0;
  const percentualNeutro = total ? Math.round((neutros / total) * 100) : 0;

  definirTexto("statTotal", total);
  definirTexto("statSat", positivos);
  definirTexto("statActive", negativos);
  definirTexto("statNeg", neutros);
  definirTexto("statGrowth", rotuloResumoPeriodoDashboard(total));
  definirTexto("statSatChange", total ? `${percentualPositivo}% do total` : "-");
  definirTexto("statNegChange", total ? `${percentualNegativo}% do total` : "-");
  definirTexto("statNeuChange", total ? `${percentualNeutro}% do total` : "-");

  renderizarGraficos({ total, positivos, negativos, neutros, percentualNegativo, feedbacks: feedbacksPeriodo }, opcoes);
  renderizarInsightsDashboard({ total, positivos, negativos, neutros, feedbacks: feedbacksPeriodo });
  renderizarResumoMensalDashboard();
}

function contarPorSentimento(sentimento, lista = AppState.feedbacks) {
  return lista.filter((feedback) => normalizarSentimento(feedback.sentimento) === sentimento).length;
}

function normalizarPeriodoDashboard(valor) {
  const texto = String(valor || "hoje").trim().toLowerCase();
  if (texto.includes("7")) return "7dias";
  if (texto.includes("30")) return "30dias";
  if (texto.includes("mes") || texto.includes("mês")) return "mes";
  return "hoje";
}

function periodoDashboardAtual() {
  return normalizarPeriodoDashboard(AppState.periodoDashboard || "Hoje");
}

function dataFeedbackDashboard(feedback) {
  const valor = feedback?.data || feedback?.created_at || feedback?.criado_em || feedback?.recebido_em;
  const data = new Date(valor);
  return Number.isNaN(data.getTime()) ? null : data;
}

function inicioDoDia(data) {
  return new Date(data.getFullYear(), data.getMonth(), data.getDate());
}

function fimDoDia(data) {
  return new Date(data.getFullYear(), data.getMonth(), data.getDate(), 23, 59, 59, 999);
}

function intervaloPeriodoDashboard(periodo = periodoDashboardAtual()) {
  const hoje = new Date();
  const fim = fimDoDia(hoje);

  if (periodo === "7dias") {
    return { inicio: inicioDoDia(new Date(hoje.getFullYear(), hoje.getMonth(), hoje.getDate() - 6)), fim };
  }

  if (periodo === "30dias") {
    return { inicio: inicioDoDia(new Date(hoje.getFullYear(), hoje.getMonth(), hoje.getDate() - 29)), fim };
  }

  if (periodo === "mes") {
    return { inicio: new Date(hoje.getFullYear(), hoje.getMonth(), 1), fim };
  }

  return { inicio: inicioDoDia(hoje), fim };
}

function obterFeedbacksPeriodoDashboard(periodo = periodoDashboardAtual()) {
  const { inicio, fim } = intervaloPeriodoDashboard(periodo);
  return AppState.feedbacks.filter((feedback) => {
    const data = dataFeedbackDashboard(feedback);
    return data && data >= inicio && data <= fim;
  });
}

function rotuloResumoPeriodoDashboard(total) {
  const periodo = periodoDashboardAtual();
  if (!total) return "-";
  if (periodo === "7dias") return `${total} em 7 dias`;
  if (periodo === "30dias") return `${total} em 30 dias`;
  if (periodo === "mes") return `${total} este mes`;
  return `${total} hoje`;
}

function usuarioPrefereReducaoMovimento() {
  return window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches || false;
}

function duracaoAnimacaoGrafico(tipo = "padrao") {
  if (usuarioPrefereReducaoMovimento()) return 0;

  return {
    pizza: 1800,
    barras: 1500,
    mensal: 1500,
    padrao: 1500
  }[tipo] || 1500;
}

function opcoesAnimacaoGrafico(tipo = "padrao", easing = "easeOutQuart") {
  return {
    duration: duracaoAnimacaoGrafico(tipo),
    easing
  };
}

function dadosPizzaDashboard(contagem) {
  return {
    labels: contagem.total ? ["Positivo", "Negativo", "Neutro"] : ["Sem dados"],
    datasets: [{
      data: contagem.total ? [contagem.positivos, contagem.negativos, contagem.neutros] : [1],
      backgroundColor: contagem.total ? ["#22c55e", "#ef4444", "#f97316"] : ["#e2e8f0"],
      borderWidth: 0,
      hoverOffset: 15
    }]
  };
}

function dadosBarrasDashboard(lista = obterFeedbacksPeriodoDashboard()) {
  return {
    labels: gerarLabelsPeriodo(),
    datasets: [
      { label: "Positivo", data: gerarSeriePeriodo("positivo", lista), backgroundColor: "#22c55e", borderRadius: 8, borderSkipped: false },
      { label: "Negativo", data: gerarSeriePeriodo("negativo", lista), backgroundColor: "#ef4444", borderRadius: 8, borderSkipped: false },
      { label: "Neutro", data: gerarSeriePeriodo("neutro", lista), backgroundColor: "#f97316", borderRadius: 8, borderSkipped: false }
    ]
  };
}

function destruirChartCanvasDuplicado(canvas, instanciaAtual) {
  if (typeof Chart === "undefined" || typeof Chart.getChart !== "function") return;
  const existente = Chart.getChart(canvas);
  if (existente && existente !== instanciaAtual) existente.destroy();
}

function renderizarGraficos(contagem, opcoes = {}) {
  const graficoPizza = document.getElementById("myPieChart");
  const graficoBarras = document.getElementById("myBarChart");
  if (!graficoPizza && !graficoBarras) return;

  if (typeof Chart === "undefined") {
    renderizarGraficosFallback(contagem, graficoPizza, graficoBarras);
    return;
  }

  const isDark = document.body.classList.contains("dark-mode");
  const fontColor = isDark ? "#f8fafc" : "#64748b";
  const gridColor = isDark ? "rgba(255,255,255,.05)" : "rgba(0,0,0,.05)";

  if (graficoPizza) {
    if (opcoes.reiniciarGraficos && AppState.graficos.sentimentos) {
      AppState.graficos.sentimentos.destroy();
      AppState.graficos.sentimentos = null;
    }

    const dadosPizza = dadosPizzaDashboard(contagem);
    const opcoesPizza = {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: {
          position: "bottom",
          labels: { color: fontColor, font: { size: 13, family: "Inter", weight: "600" }, usePointStyle: true, padding: 18 }
        },
        tooltip: {
          callbacks: {
            label: (context) => `${context.label}: ${context.parsed} feedback(s)`
          }
        }
      },
      cutout: "62%",
      animation: {
        ...opcoesAnimacaoGrafico("pizza", "easeOutCubic"),
        animateScale: true,
        animateRotate: true
      },
      transitions: {
        active: { animation: { duration: 180 } },
        resize: { animation: { duration: 220 } }
      }
    };

    destruirChartCanvasDuplicado(graficoPizza, AppState.graficos.sentimentos);

    if (AppState.graficos.sentimentos?.canvas === graficoPizza) {
      AppState.graficos.sentimentos.data = dadosPizza;
      AppState.graficos.sentimentos.options = opcoesPizza;
      AppState.graficos.sentimentos.update();
    } else {
      AppState.graficos.sentimentos?.destroy();
      AppState.graficos.sentimentos = new Chart(graficoPizza, {
      type: "doughnut",
      data: dadosPizza,
      options: opcoesPizza
      });
    }
  }

  if (graficoBarras) {
    if (opcoes.reiniciarGraficos && AppState.graficos.semana) {
      AppState.graficos.semana.destroy();
      AppState.graficos.semana = null;
    }

    const dadosBarras = dadosBarrasDashboard(contagem.feedbacks || obterFeedbacksPeriodoDashboard());
    const opcoesBarras = {
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        y: {
          beginAtZero: true,
          suggestedMax: Math.max(3, contagem.total),
          ticks: { color: fontColor, precision: 0, stepSize: 1 },
          grid: { color: gridColor }
        },
        x: {
          ticks: { color: fontColor },
          grid: { display: false }
        }
      },
      plugins: {
        legend: {
          position: "top",
          labels: { color: fontColor, font: { family: "Inter", weight: "600" }, usePointStyle: true }
        },
        tooltip: {
          callbacks: {
            label: (context) => `${context.dataset.label}: ${context.parsed.y} feedback(s)`
          }
        }
      },
      animation: {
        ...opcoesAnimacaoGrafico("barras", "easeOutQuart"),
        delay: (context) => context.type === "data" ? context.dataIndex * 55 : 0
      },
      transitions: {
        active: { animation: { duration: 180 } },
        resize: { animation: { duration: 220 } }
      }
    };

    destruirChartCanvasDuplicado(graficoBarras, AppState.graficos.semana);

    if (AppState.graficos.semana?.canvas === graficoBarras) {
      AppState.graficos.semana.data = dadosBarras;
      AppState.graficos.semana.options = opcoesBarras;
      AppState.graficos.semana.update();
    } else {
      AppState.graficos.semana?.destroy();
      AppState.graficos.semana = new Chart(graficoBarras, {
      type: "bar",
      data: dadosBarras,
      options: opcoesBarras
      });
    }
  }
}

function prepararCanvasFallback(canvas) {
  if (!canvas) return null;

  const largura = Math.max(280, Math.floor(canvas.clientWidth || 420));
  const altura = Math.max(220, Math.floor(canvas.clientHeight || 260));
  canvas.width = largura;
  canvas.height = altura;

  const contexto = canvas.getContext?.("2d");
  if (!contexto) return null;

  contexto.clearRect(0, 0, largura, altura);
  contexto.font = "600 13px Inter, Arial, sans-serif";
  contexto.textBaseline = "middle";
  return { contexto, largura, altura };
}

function renderizarGraficosFallback(contagem, graficoPizza, graficoBarras) {
  animarCanvasFallback(graficoPizza, (progresso) => desenharPizzaFallback(contagem, graficoPizza, progresso), "pizza");
  animarCanvasFallback(graficoBarras, (progresso) => desenharBarrasFallback(graficoBarras, progresso, contagem.feedbacks || []), "barras");
}

function animarCanvasFallback(canvas, desenhar, tipo = "padrao") {
  if (!canvas) return;

  if (canvas._insightAnimacaoFrame) {
    cancelAnimationFrame(canvas._insightAnimacaoFrame);
    canvas._insightAnimacaoFrame = null;
  }

  const duracao = duracaoAnimacaoGrafico(tipo);
  if (!duracao) {
    desenhar(1);
    return;
  }

  const inicio = performance.now();
  const executar = (agora) => {
    const bruto = Math.min(1, (agora - inicio) / duracao);
    const progresso = 1 - Math.pow(1 - bruto, 4);
    desenhar(progresso);
    if (bruto < 1) {
      canvas._insightAnimacaoFrame = requestAnimationFrame(executar);
    } else {
      canvas._insightAnimacaoFrame = null;
    }
  };
  canvas._insightAnimacaoFrame = requestAnimationFrame(executar);
}

function desenharPizzaFallback(contagem, canvas, progresso = 1) {
  const preparado = prepararCanvasFallback(canvas);
  if (!preparado) return;

  const { contexto, largura, altura } = preparado;
  const dados = contagem.total
    ? [
        { rotulo: "Positivo", valor: contagem.positivos, cor: "#22c55e" },
        { rotulo: "Negativo", valor: contagem.negativos, cor: "#ef4444" },
        { rotulo: "Neutro", valor: contagem.neutros, cor: "#f97316" }
      ]
    : [{ rotulo: "Sem dados", valor: 1, cor: "#e2e8f0" }];

  const total = dados.reduce((soma, item) => soma + item.valor, 0) || 1;
  const raio = Math.min(largura, altura) * 0.25;
  const centroX = largura / 2;
  const centroY = altura * 0.43;
  let inicio = -Math.PI / 2;
  const progressoSeguro = Math.max(0, Math.min(1, progresso));

  dados.forEach((item) => {
    const fatia = (item.valor / total) * Math.PI * 2 * progressoSeguro;
    contexto.beginPath();
    contexto.moveTo(centroX, centroY);
    contexto.arc(centroX, centroY, raio, inicio, inicio + fatia);
    contexto.closePath();
    contexto.fillStyle = item.cor;
    contexto.fill();
    inicio += fatia;
  });

  contexto.globalCompositeOperation = "destination-out";
  contexto.beginPath();
  contexto.arc(centroX, centroY, raio * 0.58, 0, Math.PI * 2);
  contexto.fill();
  contexto.globalCompositeOperation = "source-over";

  const texto = document.body.classList.contains("dark-mode") ? "#f8fafc" : "#64748b";
  dados.forEach((item, index) => {
    const x = centroX - 130 + index * 98;
    const y = altura - 34;
    contexto.fillStyle = item.cor;
    contexto.beginPath();
    contexto.arc(x, y, 7, 0, Math.PI * 2);
    contexto.fill();
    contexto.fillStyle = texto;
    contexto.fillText(item.rotulo, x + 12, y);
  });
}

function desenharBarrasFallback(canvas, progresso = 1, lista = obterFeedbacksPeriodoDashboard()) {
  const preparado = prepararCanvasFallback(canvas);
  if (!preparado) return;

  const { contexto, largura, altura } = preparado;
  const labels = gerarLabelsPeriodo();
  const series = [
    { rotulo: "Positivo", dados: gerarSeriePeriodo("positivo", lista), cor: "#22c55e" },
    { rotulo: "Negativo", dados: gerarSeriePeriodo("negativo", lista), cor: "#ef4444" },
    { rotulo: "Neutro", dados: gerarSeriePeriodo("neutro", lista), cor: "#f97316" }
  ];
  const texto = document.body.classList.contains("dark-mode") ? "#f8fafc" : "#64748b";
  const grade = document.body.classList.contains("dark-mode") ? "rgba(255,255,255,.08)" : "rgba(15,23,42,.10)";
  const maximo = Math.max(3, ...series.flatMap((serie) => serie.dados));
  const margem = { topo: 34, direita: 22, baixo: 42, esquerda: 34 };
  const areaW = largura - margem.esquerda - margem.direita;
  const areaH = altura - margem.topo - margem.baixo;
  const grupoW = areaW / labels.length;
  const barraW = Math.max(6, Math.min(18, grupoW / 5));
  const progressoSeguro = Math.max(0, Math.min(1, progresso));

  contexto.strokeStyle = grade;
  contexto.fillStyle = texto;
  contexto.font = "600 12px Inter, Arial, sans-serif";

  for (let i = 0; i <= maximo; i += 1) {
    const y = margem.topo + areaH - (i / maximo) * areaH;
    contexto.beginPath();
    contexto.moveTo(margem.esquerda, y);
    contexto.lineTo(largura - margem.direita, y);
    contexto.stroke();
  }

  labels.forEach((label, labelIndex) => {
    const centro = margem.esquerda + grupoW * labelIndex + grupoW / 2;
    contexto.fillStyle = texto;
    contexto.fillText(label, centro - 10, altura - 18);

    series.forEach((serie, serieIndex) => {
      const valor = serie.dados[labelIndex] || 0;
      const atraso = (labelIndex * 0.035) + (serieIndex * 0.018);
      const progressoBarra = Math.max(0, Math.min(1, (progressoSeguro - atraso) / 0.82));
      const barraH = (valor / maximo) * areaH * progressoBarra;
      const x = centro + (serieIndex - 1) * (barraW + 4) - barraW / 2;
      const y = margem.topo + areaH - barraH;
      contexto.fillStyle = serie.cor;
      contexto.fillRect(x, y, barraW, Math.max(2, barraH));
    });
  });

  series.forEach((serie, index) => {
    const x = margem.esquerda + index * 94;
    contexto.fillStyle = serie.cor;
    contexto.beginPath();
    contexto.arc(x, 15, 6, 0, Math.PI * 2);
    contexto.fill();
    contexto.fillStyle = texto;
    contexto.fillText(serie.rotulo, x + 12, 15);
  });
}

function gerarLabelsPeriodo() {
  return gerarBucketsPeriodoDashboard().map((bucket) => bucket.rotulo);
}

function formatarDiaMesDashboard(data) {
  return new Intl.DateTimeFormat("pt-BR", { day: "2-digit", month: "2-digit" }).format(data);
}

function gerarBucketsPeriodoDashboard(periodo = periodoDashboardAtual()) {
  const hoje = new Date();

  if (periodo === "hoje") {
    return [0, 4, 8, 12, 16, 20].map((hora, indice, horas) => {
      const inicio = new Date(hoje.getFullYear(), hoje.getMonth(), hoje.getDate(), hora);
      const proximaHora = horas[indice + 1] ?? 24;
      const fim = new Date(hoje.getFullYear(), hoje.getMonth(), hoje.getDate(), proximaHora, 0, 0, -1);
      return { rotulo: `${String(hora).padStart(2, "0")}h`, inicio, fim };
    });
  }

  if (periodo === "7dias") {
    return Array.from({ length: 7 }, (_, indice) => {
      const data = new Date(hoje.getFullYear(), hoje.getMonth(), hoje.getDate() - (6 - indice));
      return { rotulo: formatarDiaMesDashboard(data), inicio: inicioDoDia(data), fim: fimDoDia(data) };
    });
  }

  if (periodo === "30dias") {
    const inicioBase = inicioDoDia(new Date(hoje.getFullYear(), hoje.getMonth(), hoje.getDate() - 29));
    return Array.from({ length: 6 }, (_, indice) => {
      const inicio = new Date(inicioBase.getFullYear(), inicioBase.getMonth(), inicioBase.getDate() + indice * 5);
      const fim = fimDoDia(new Date(inicioBase.getFullYear(), inicioBase.getMonth(), inicioBase.getDate() + indice * 5 + 4));
      return { rotulo: `${formatarDiaMesDashboard(inicio)}-${formatarDiaMesDashboard(fim)}`, inicio, fim };
    });
  }

  const primeiroDia = new Date(hoje.getFullYear(), hoje.getMonth(), 1);
  const buckets = [];
  for (let inicio = new Date(primeiroDia); inicio <= hoje; inicio.setDate(inicio.getDate() + 7)) {
    const fim = fimDoDia(new Date(inicio.getFullYear(), inicio.getMonth(), inicio.getDate() + 6));
    buckets.push({
      rotulo: `${formatarDiaMesDashboard(inicio)}-${formatarDiaMesDashboard(fim > hoje ? hoje : fim)}`,
      inicio: inicioDoDia(inicio),
      fim: fim > hoje ? fimDoDia(hoje) : fim
    });
  }
  return buckets.length ? buckets : [{ rotulo: formatarDiaMesDashboard(hoje), inicio: inicioDoDia(hoje), fim: fimDoDia(hoje) }];
}

function gerarSeriePeriodo(sentimento, lista = obterFeedbacksPeriodoDashboard()) {
  const buckets = gerarBucketsPeriodoDashboard();
  const serie = buckets.map(() => 0);
  lista.forEach((feedback) => {
    if (normalizarSentimento(feedback.sentimento) !== sentimento) return;
    const data = dataFeedbackDashboard(feedback);
    if (!data) return;
    const indice = buckets.findIndex((bucket) => data >= bucket.inicio && data <= bucket.fim);
    if (indice >= 0) serie[indice] += 1;
  });
  return serie;
}

function renderizarInsightsDashboard(contagem) {
  const lista = document.getElementById("insightList");
  if (!lista) return;

  const feedbacksPeriodo = contagem.feedbacks || obterFeedbacksPeriodoDashboard();
  const pendentes = feedbacksPeriodo.filter((feedback) => normalizarStatusDashboard(feedback.status) === "pendente").length;
  const citouTempo = feedbacksPeriodo.some((feedback) => /tempo|demor|prazo|aguard/i.test(feedback.mensagem || feedback.categoria || ""));
  const neutros = contagem.neutros || 0;

  const insights = [
    {
      tipo: "danger",
      icone: "fa-triangle-exclamation",
      titulo: `${Math.max(pendentes, contagem.negativos)} feedback negativo/pendente precisa de resposta`,
      texto: "Priorize casos com status pendente para reduzir risco de insatisfacao."
    },
    {
      tipo: "warning",
      icone: "fa-clock",
      titulo: citouTempo ? "Tempo de atendimento foi citado como problema" : "Monitorar tempo medio de atendimento",
      texto: "Use a categorizacao para identificar gargalos recorrentes no suporte."
    },
    {
      tipo: "success",
      icone: "fa-whatsapp",
      familia: "fa-brands",
      titulo: "Acompanhar respostas para mensagens pendentes",
      texto: "Use a analise da IA para priorizar retorno e orientar o atendimento."
    },
    {
      tipo: "info",
      icone: "fa-chart-line",
      titulo: `Acompanhar evolucao dos ${neutros} feedbacks neutros`,
      texto: "Feedbacks neutros podem indicar duvidas, atraso de retorno ou falta de clareza."
    }
  ];

  lista.innerHTML = insights.map((item) => `
    <article class="insight-item ${item.tipo}">
      <div class="insight-icon"><i class="${item.familia || "fa-solid"} ${item.icone}" aria-hidden="true"></i></div>
      <div>
        <strong>${escaparHtml(item.titulo)}</strong>
        <p>${escaparHtml(item.texto)}</p>
      </div>
    </article>
  `).join("");
}

function obterChaveMes(data) {
  const valor = new Date(data);
  if (Number.isNaN(valor.getTime())) return "";
  return `${valor.getFullYear()}-${String(valor.getMonth() + 1).padStart(2, "0")}`;
}

function formatarMesAno(chaveMes) {
  const [ano, mes] = String(chaveMes || obterChaveMes(new Date())).split("-").map(Number);
  const data = new Date(ano, (mes || 1) - 1, 1);
  return new Intl.DateTimeFormat("pt-BR", { month: "long", year: "numeric" }).format(data);
}

function criarRegistroMensal(chaveMes) {
  return {
    chave: chaveMes,
    mes: formatarMesAno(chaveMes),
    total: 0,
    positivos: 0,
    neutros: 0,
    negativos: 0,
    qualidade: 0
  };
}

function gerarDadosMensais() {
  const meses = new Map();
  const hoje = new Date();

  for (let indice = 5; indice >= 0; indice -= 1) {
    const data = new Date(hoje.getFullYear(), hoje.getMonth() - indice, 1);
    const chave = obterChaveMes(data);
    meses.set(chave, criarRegistroMensal(chave));
  }

  AppState.feedbacks.forEach((feedback) => {
    const chave = obterChaveMes(feedback.data);
    if (!chave) return;
    if (!meses.has(chave)) meses.set(chave, criarRegistroMensal(chave));

    const registro = meses.get(chave);
    const sentimento = normalizarSentimento(feedback.sentimento);
    registro.total += 1;
    if (sentimento === "positivo") registro.positivos += 1;
    if (sentimento === "neutro") registro.neutros += 1;
    if (sentimento === "negativo") registro.negativos += 1;
  });

  return [...meses.values()]
    .sort((a, b) => a.chave.localeCompare(b.chave))
    .map((registro) => ({
      ...registro,
      qualidade: registro.total
        ? Math.round(((registro.positivos + registro.neutros * 0.5) / registro.total) * 100)
        : 0
    }));
}

function gerarExplicacaoMensal(dados, indiceAtual = dados.length - 1) {
  const atual = dados[indiceAtual];
  const anterior = dados[indiceAtual - 1];
  if (!atual) return "Ainda nao ha dados suficientes para gerar uma analise mensal.";
  if (!anterior) return "Este e o primeiro mes com dados disponiveis para comparacao.";

  if (atual.negativos > anterior.negativos) {
    return "Este mes teve aumento de feedbacks negativos em comparacao ao mes anterior.";
  }
  if (atual.qualidade > anterior.qualidade) {
    return "A qualidade/satisfacao melhorou em comparacao ao mes anterior.";
  }
  if (atual.total > anterior.total) {
    return "O volume de feedbacks aumentou, mantendo a base de acompanhamento mais rica.";
  }
  return "Os indicadores ficaram estaveis em comparacao ao mes anterior.";
}

function rotuloMesCurto(chaveMes) {
  const [ano, mes] = String(chaveMes || obterChaveMes(new Date())).split("-").map(Number);
  const data = new Date(ano, (mes || 1) - 1, 1);
  const mesCurto = new Intl.DateTimeFormat("pt-BR", { month: "short" }).format(data).replace(".", "");
  return `${mesCurto}/${String(ano).slice(-2)}`;
}

function renderizarResumoMensalDashboard() {
  const lista = document.getElementById("monthlySummary");
  if (!lista) return;

  const dados = gerarDadosMensais();
  const mesAtual = dados.find((item) => item.chave === obterChaveMes(new Date())) || dados[dados.length - 1] || criarRegistroMensal(obterChaveMes(new Date()));

  lista.innerHTML = `
    <article class="monthly-card">
      <div class="monthly-top">
        <div>
          <span>Mes atual</span>
          <strong>${escaparHtml(mesAtual.mes)}</strong>
        </div>
        <div class="quality-ring">${mesAtual.qualidade}%</div>
      </div>
      <div class="monthly-stats">
        <div><span>Total</span><strong>${mesAtual.total}</strong></div>
        <div><span>Positivos</span><strong class="text-green">${mesAtual.positivos}</strong></div>
        <div><span>Neutros</span><strong class="text-orange">${mesAtual.neutros}</strong></div>
        <div><span>Negativos</span><strong class="text-red">${mesAtual.negativos}</strong></div>
      </div>
      <p>${escaparHtml(gerarExplicacaoMensal(dados, dados.findIndex((item) => item.chave === mesAtual.chave)))}</p>
      <button class="btn-primary full" type="button" onclick="abrirComparativoMensal()">Ver analise mensal</button>
    </article>
  `;
}

function resolverChaveComparativoMensal(dados, selecao) {
  if (Number.isInteger(selecao)) return dados[selecao]?.chave || "todos";
  const chave = String(selecao || "todos");
  return chave === "todos" || dados.some((item) => item.chave === chave) ? chave : "todos";
}

function selecionarMesComparativo(chave) {
  AppState.mesComparativo = String(chave || "todos");
  abrirComparativoMensal(AppState.mesComparativo);
}

function abrirComparativoMensal(selecao = AppState.mesComparativo || "todos") {
  const dados = gerarDadosMensais();
  const chaveSelecionada = resolverChaveComparativoMensal(dados, selecao);
  const selecionado = dados.find((item) => item.chave === chaveSelecionada) || null;
  const dadosExibidos = selecionado ? [selecionado] : dados;
  const indiceSelecionado = selecionado ? dados.findIndex((item) => item.chave === selecionado.chave) : -1;
  const periodoTitulo = selecionado ? selecionado.mes : "Todos os meses";
  const explicacao = selecionado
    ? gerarExplicacaoMensal(dados, indiceSelecionado)
    : "Comparacao geral entre os meses disponiveis, ordenados por mes e ano.";
  AppState.mesComparativo = chaveSelecionada;

  let overlay = document.getElementById("monthlyModalOverlay");
  if (!overlay) {
    overlay = document.createElement("div");
    overlay.id = "monthlyModalOverlay";
    overlay.className = "modal-overlay";
    overlay.addEventListener("click", (evento) => {
      if (evento.target === overlay) fecharComparativoMensal();
    });
    (document.getElementById("app") || document.body).appendChild(overlay);
  }

  overlay.innerHTML = `
    <div class="modal-card monthly-modal-card" role="dialog" aria-modal="true" aria-labelledby="monthlyModalTitle">
      <button class="modal-close" type="button" onclick="fecharComparativoMensal()" aria-label="Fechar">x</button>
      <div class="modal-header-block">
        <span class="eyebrow">Analise mensal</span>
        <h3 id="monthlyModalTitle">Comparativo mensal de feedbacks</h3>
        <p>${escaparHtml(explicacao)}</p>
      </div>

      <div class="monthly-nav">
        <label for="monthlyPeriodSelect">Periodo do comparativo</label>
        <select id="monthlyPeriodSelect" class="monthly-select" onchange="selecionarMesComparativo(this.value)">
          <option value="todos" ${chaveSelecionada === "todos" ? "selected" : ""}>Todos os meses</option>
          ${dados.map((item) => `<option value="${escaparHtml(item.chave)}" ${item.chave === chaveSelecionada ? "selected" : ""}>${escaparHtml(item.mes)}</option>`).join("")}
        </select>
        <strong>${escaparHtml(periodoTitulo)}</strong>
      </div>

      <div class="monthly-chart-card">
        <div>
          <h4>${selecionado ? "Sentimentos do mes selecionado" : "Evolucao dos sentimentos por mes"}</h4>
          <p>${selecionado ? `Positivos, neutros e negativos de ${escaparHtml(selecionado.mes)}.` : "Comparacao entre os meses disponiveis, sem duplicar periodos."}</p>
        </div>
        <div class="monthly-chart-area">
          <canvas id="monthlyComparisonChart"></canvas>
        </div>
      </div>

      <div class="monthly-table-wrap">
        <table class="monthly-table">
          <thead>
            <tr>
              <th>Mes</th>
              <th>Total de feedbacks</th>
              <th>Positivos</th>
              <th>Neutros</th>
              <th>Negativos</th>
              <th>Qualidade</th>
            </tr>
          </thead>
          <tbody>
            ${dadosExibidos.map((item) => `
              <tr class="${item.chave === chaveSelecionada ? "selected" : ""}">
                <td>${escaparHtml(item.mes)}</td>
                <td>${item.total}</td>
                <td>${item.positivos}</td>
                <td>${item.neutros}</td>
                <td>${item.negativos}</td>
                <td><span class="quality-badge">${item.qualidade}%</span></td>
              </tr>
            `).join("")}
          </tbody>
        </table>
      </div>
    </div>
  `;

  overlay.classList.add("show");
  document.body.classList.add("modal-open");
  window.requestAnimationFrame(() => renderizarGraficoComparativoMensal(dados, chaveSelecionada));
}

function renderizarGraficoComparativoMensal(dados, chaveSelecionada = "todos") {
  const canvas = document.getElementById("monthlyComparisonChart");
  if (!canvas) return;

  const isDark = document.body.classList.contains("dark-mode");
  const fontColor = isDark ? "#f8fafc" : "#64748b";
  const gridColor = isDark ? "rgba(255,255,255,.07)" : "rgba(15,23,42,.08)";
  const selecionado = dados.find((item) => item.chave === chaveSelecionada) || null;
  const dadosSentimentos = selecionado
    ? [selecionado.positivos || 0, selecionado.neutros || 0, selecionado.negativos || 0]
    : dados.flatMap((item) => [item.positivos || 0, item.neutros || 0, item.negativos || 0]);

  AppState.graficos.mensal?.destroy();
  AppState.graficos.mensal = null;

  if (typeof Chart === "undefined") {
    animarCanvasFallback(canvas, (progresso) => desenharGraficoMensalFallback(canvas, dados, chaveSelecionada, progresso), "mensal");
    return;
  }

  const configuracaoDados = selecionado
    ? {
        labels: ["Positivos", "Neutros", "Negativos"],
        datasets: [{
          label: `Feedbacks de ${selecionado.mes}`,
          data: dadosSentimentos,
          backgroundColor: ["#22c55e", "#f97316", "#ef4444"],
          hoverBackgroundColor: ["#16a34a", "#ea580c", "#dc2626"],
          borderRadius: 8,
          borderSkipped: false
        }]
      }
    : {
        labels: dados.map((item) => rotuloMesCurto(item.chave)),
        datasets: [
          { label: "Positivos", data: dados.map((item) => item.positivos), backgroundColor: "#22c55e", borderRadius: 7, borderSkipped: false },
          { label: "Neutros", data: dados.map((item) => item.neutros), backgroundColor: "#f97316", borderRadius: 7, borderSkipped: false },
          { label: "Negativos", data: dados.map((item) => item.negativos), backgroundColor: "#ef4444", borderRadius: 7, borderSkipped: false }
        ]
      };

  AppState.graficos.mensal = new Chart(canvas, {
    type: "bar",
    data: configuracaoDados,
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: {
        ...opcoesAnimacaoGrafico("mensal", "easeOutQuart"),
        delay: (context) => context.type === "data" ? context.dataIndex * 35 : 0
      },
      scales: {
        y: {
          beginAtZero: true,
          suggestedMax: Math.max(3, ...dadosSentimentos),
          ticks: { color: fontColor, precision: 0, stepSize: 1 },
          grid: { color: gridColor }
        },
        x: {
          ticks: { color: fontColor },
          grid: { display: false }
        }
      },
      plugins: {
        legend: {
          position: "top",
          labels: { color: fontColor, font: { family: "Inter", weight: "700" }, usePointStyle: true }
        },
        tooltip: {
          callbacks: {
            title: (itens) => selecionado ? selecionado.mes : (itens?.[0]?.label || "Todos os meses"),
            label: (context) => `${context.label}: ${context.parsed.y} feedback(s)`
          }
        }
      }
    }
  });
}

function desenharGraficoMensalFallback(canvas, dados, chaveSelecionada, progresso = 1) {
  const preparado = prepararCanvasFallback(canvas);
  if (!preparado) return;

  const { contexto, largura, altura } = preparado;
  const texto = document.body.classList.contains("dark-mode") ? "#f8fafc" : "#64748b";
  const grade = document.body.classList.contains("dark-mode") ? "rgba(255,255,255,.08)" : "rgba(15,23,42,.10)";
  const selecionado = dados.find((item) => item.chave === chaveSelecionada) || null;
  const progressoSeguro = Math.max(0, Math.min(1, progresso));

  if (!selecionado) {
    const registros = dados.slice(-6);
    const seriesGerais = [
      { rotulo: "Positivos", campo: "positivos", cor: "#22c55e" },
      { rotulo: "Neutros", campo: "neutros", cor: "#f97316" },
      { rotulo: "Negativos", campo: "negativos", cor: "#ef4444" }
    ];
    const maximoGeral = Math.max(3, ...registros.flatMap((item) => seriesGerais.map((serie) => item[serie.campo] || 0)));
    const margemGeral = { topo: 36, direita: 18, baixo: 42, esquerda: 34 };
    const areaWGeral = largura - margemGeral.esquerda - margemGeral.direita;
    const areaHGeral = altura - margemGeral.topo - margemGeral.baixo;
    const grupoWGeral = areaWGeral / Math.max(1, registros.length);
    const barraWGeral = Math.max(8, Math.min(22, (grupoWGeral - 10) / 3));

    contexto.strokeStyle = grade;
    contexto.fillStyle = texto;
    contexto.font = "700 11px Inter, Arial, sans-serif";
    for (let linha = 0; linha <= 4; linha += 1) {
      const y = margemGeral.topo + areaHGeral - (linha / 4) * areaHGeral;
      contexto.beginPath();
      contexto.moveTo(margemGeral.esquerda, y);
      contexto.lineTo(largura - margemGeral.direita, y);
      contexto.stroke();
    }

    registros.forEach((registro, registroIndex) => {
      const centro = margemGeral.esquerda + grupoWGeral * registroIndex + grupoWGeral / 2;
      seriesGerais.forEach((serie, serieIndex) => {
        const valor = registro[serie.campo] || 0;
        const atraso = registroIndex * 0.025 + serieIndex * 0.018;
        const progressoBarra = Math.max(0, Math.min(1, (progressoSeguro - atraso) / 0.82));
        const barraH = (valor / maximoGeral) * areaHGeral * progressoBarra;
        const x = centro + (serieIndex - 1) * (barraWGeral + 3) - barraWGeral / 2;
        contexto.fillStyle = serie.cor;
        contexto.fillRect(x, margemGeral.topo + areaHGeral - barraH, barraWGeral, Math.max(2, barraH));
      });
      contexto.fillStyle = texto;
      contexto.fillText(rotuloMesCurto(registro.chave), centro - 15, altura - 16);
    });

    seriesGerais.forEach((serie, indice) => {
      const x = margemGeral.esquerda + indice * 96;
      contexto.fillStyle = serie.cor;
      contexto.fillRect(x, 10, 10, 10);
      contexto.fillStyle = texto;
      contexto.fillText(serie.rotulo, x + 15, 19);
    });
    return;
  }

  const series = [
    { rotulo: "Positivos", valor: 0, cor: "#22c55e" },
    { rotulo: "Neutros", valor: 0, cor: "#f97316" },
    { rotulo: "Negativos", valor: 0, cor: "#ef4444" }
  ];
  series[0].valor = selecionado.positivos || 0;
  series[1].valor = selecionado.neutros || 0;
  series[2].valor = selecionado.negativos || 0;
  const maximo = Math.max(3, ...series.map((serie) => serie.valor));
  const margem = { topo: 36, direita: 18, baixo: 40, esquerda: 34 };
  const areaW = largura - margem.esquerda - margem.direita;
  const areaH = altura - margem.topo - margem.baixo;
  const grupoW = areaW / Math.max(1, series.length);
  const barraW = Math.max(28, Math.min(72, grupoW * 0.34));

  contexto.strokeStyle = grade;
  contexto.fillStyle = texto;
  contexto.font = "700 12px Inter, Arial, sans-serif";

  for (let linha = 0; linha <= maximo; linha += 1) {
    const y = margem.topo + areaH - (linha / maximo) * areaH;
    contexto.beginPath();
    contexto.moveTo(margem.esquerda, y);
    contexto.lineTo(largura - margem.direita, y);
    contexto.stroke();
  }

  series.forEach((serie, indice) => {
    const centro = margem.esquerda + grupoW * indice + grupoW / 2;
    const atraso = indice * 0.06;
    const progressoBarra = Math.max(0, Math.min(1, (progressoSeguro - atraso) / 0.82));
    const barraH = (serie.valor / maximo) * areaH * progressoBarra;
    const x = centro - barraW / 2;
    const y = margem.topo + areaH - barraH;
    contexto.fillStyle = serie.cor;
    contexto.fillRect(x, y, barraW, Math.max(2, barraH));
    contexto.fillStyle = texto;
    contexto.fillText(serie.rotulo, centro - 26, altura - 16);
  });

  series.forEach((serie, indice) => {
    const x = margem.esquerda + indice * 100;
    contexto.fillStyle = serie.cor;
    contexto.beginPath();
    contexto.arc(x, 16, 6, 0, Math.PI * 2);
    contexto.fill();
    contexto.fillStyle = texto;
    contexto.fillText(serie.rotulo, x + 12, 16);
  });
}

function fecharComparativoMensal() {
  const overlay = document.getElementById("monthlyModalOverlay");
  overlay?.classList.remove("show");
  document.body.classList.remove("modal-open");
}

function normalizarStatusDashboard(status) {
  const valor = String(status || "").toLowerCase();
  if (valor.includes("respond")) return "respondido";
  if (valor.includes("anal")) return "em-analise";
  return "pendente";
}

function configurarFiltrosDashboard() {
  document.querySelectorAll(".period-btn").forEach((botao) => {
    if (botao.dataset.dashboardFilterReady === "true") return;
    botao.dataset.dashboardFilterReady = "true";
    botao.setAttribute("aria-pressed", botao.classList.contains("active") ? "true" : "false");

    botao.addEventListener("click", () => {
      document.querySelectorAll(".period-btn").forEach((item) => item.classList.remove("active"));
      document.querySelectorAll(".period-btn").forEach((item) => item.setAttribute("aria-pressed", "false"));
      botao.classList.add("active");
      botao.setAttribute("aria-pressed", "true");
      AppState.periodoDashboard = botao.textContent.trim();
      atualizarDashboard({ reiniciarGraficos: true });
      toast(`Periodo selecionado: ${AppState.periodoDashboard}.`);
    });
  });

  return true;
}

window.carregarFeedbacks = carregarFeedbacks;
window.atualizarDashboard = atualizarDashboard;
window.configurarFiltrosDashboard = configurarFiltrosDashboard;
window.gerarDadosMensais = gerarDadosMensais;
window.obterChaveMes = obterChaveMes;
window.resolverChaveComparativoMensal = resolverChaveComparativoMensal;
window.abrirComparativoMensal = abrirComparativoMensal;
window.selecionarMesComparativo = selecionarMesComparativo;
window.renderizarGraficoComparativoMensal = renderizarGraficoComparativoMensal;
window.fecharComparativoMensal = fecharComparativoMensal;
