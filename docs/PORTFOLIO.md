# Material de portfólio

## Descrição curta para o GitHub

Plataforma full stack para análise e monitoramento de feedbacks com FastAPI, Supabase, JavaScript, inteligência artificial e dashboards.

## Descrição para LinkedIn

Desenvolvi o InSight, uma aplicação full stack para centralizar e analisar feedbacks de clientes. O projeto combina frontend responsivo em JavaScript, API FastAPI, autenticação e banco no Supabase, classificação de sentimentos com Gemini, dashboard com Chart.js e integrações condicionais com Brevo e WhatsApp Cloud API. Também implementei isolamento de dados por empresa, tratamento de falhas externas, fallback de IA e testes automatizados com mocks.

## Descrição para currículo

**InSight — plataforma de análise de feedbacks:** desenvolvimento full stack com FastAPI, JavaScript, Supabase/PostgreSQL, autenticação, RLS, dashboard Chart.js, classificação de sentimentos com Gemini, integração de e-mail e estrutura de WhatsApp Cloud API; suíte automatizada sem chamadas externas reais.

## Apresentação de dois minutos

O InSight nasceu para resolver um problema comum: feedbacks chegam por vários canais e acabam dispersos, dificultando enxergar padrões e priorizar reclamações. Eu desenvolvi uma aplicação web que centraliza esses feedbacks, separa os dados por empresa e apresenta indicadores em um dashboard.

No backend usei FastAPI e Supabase. A autenticação acontece no Supabase Auth, mas todas as consultas relevantes passam pelo backend, que recupera a empresa vinculada ao funcionário e aplica esse filtro. Para reforçar o isolamento, os scripts SQL também configuram Row Level Security.

A análise de sentimento usa Gemini com resposta estruturada. Quando a API não está disponível, o sistema registra a limitação e usa um fallback simples para o fluxo textual continuar de forma transparente. Também implementei confirmação de cadastro por e-mail, recuperação de senha e a estrutura da WhatsApp Cloud API, mantendo o envio externo desabilitado por padrão.

Um foco importante foi confiabilidade: timeouts, mensagens de erro compreensíveis, logs mascarados e testes com mocks para não chamar Supabase, Gemini, Meta ou Brevo. O projeto demonstra integração de sistemas, segurança, modelagem multiempresa e cuidado com experiência do usuário.

## Principais desafios

- Manter o vínculo entre Supabase Auth, funcionário e empresa.
- Impedir mistura de dados entre organizações.
- Lidar com indisponibilidade e respostas inconsistentes de APIs externas.
- Processar texto e áudio sem registrar credenciais ou dados sensíveis.
- Sincronizar estado de autenticação, renovação de sessão e interface.
- Garantir que filtros mensais não misturem meses de anos diferentes.

## Principais aprendizados

- RLS e validação de backend devem ser usadas em conjunto.
- Service Role nunca pode chegar ao frontend.
- Integrações externas precisam de timeout, fallback e estados condicionais claros.
- Testes de integração devem usar mocks por padrão.
- Logs operacionais precisam ajudar no diagnóstico sem expor pessoas ou segredos.
- Um portfólio confiável deve diferenciar “implementado”, “testado com mock” e “validado em serviço real”.

## Perguntas de entrevista

### Como o projeto separa dados por empresa?

O UUID autenticado é associado a `funcionarios`, que contém `empresa_id`. As rotas privadas recuperam esse vínculo e filtram consultas pelo identificador da empresa. O navegador não escolhe livremente o `empresa_id`. Os scripts também configuram RLS como segunda barreira.

### Por que a Service Role fica no backend?

Porque ela ignora políticas RLS e tem privilégios administrativos. Colocá-la no JavaScript permitiria que qualquer visitante a copiasse. No InSight ela é lida apenas do ambiente do processo FastAPI.

### O que ocorre quando o Gemini falha?

A análise textual captura a falha, remove eventuais chaves do texto de erro, registra um estado seguro e usa uma classificação heurística limitada. O resultado informa `ia_modelo=fallback`, portanto o sistema não finge que a IA externa respondeu.

### Como o sistema evita envio acidental pelo WhatsApp?

Há controles separados para habilitar envio e respostas. Por padrão ambos ficam falsos. O modo de demonstração também bloqueia chamada à Meta, e os testes verificam que a função HTTP não é acionada.

### Como os testes evitam efeitos externos?

Supabase, Gemini, Brevo/SMTP e Meta são substituídos por mocks. A suíte valida contratos, erros, timeouts, segurança e regras sem usar credenciais reais.

### Qual parte você refatoraria primeiro?

Separaria `backend/main.py` em routers, serviços de domínio e repositórios. A implementação atual funciona e tem cobertura, mas a modularização reduziria acoplamento e facilitaria evolução.

## Nome, descrição e tópicos sugeridos

- Nome: `insight-feedback-analytics`
- Descrição: `Plataforma full stack para análise e monitoramento de feedbacks com FastAPI, Supabase, JavaScript, inteligência artificial e dashboards.`
- Tópicos: `fastapi`, `python`, `javascript`, `supabase`, `postgresql`, `chartjs`, `feedback-analysis`, `sentiment-analysis`, `dashboard`, `portfolio`, `tcc`
