<div align="center">
  <img src="frontend/assets/logo4.png" alt="InSight" width="240">
  <h1>InSight — Feedback Analytics</h1>
  <p>Plataforma web para centralização, classificação e monitoramento de feedbacks de clientes.</p>
</div>

## Sobre o projeto

InSight é uma plataforma web para centralização, classificação e monitoramento de feedbacks de clientes. O sistema utiliza inteligência artificial para identificar sentimentos, organiza dados por empresa e apresenta métricas em um dashboard interativo.

O projeto foi desenvolvido em colaboração como Trabalho de Conclusão de Curso do curso Técnico em Informática para Internet e organizado neste repositório como portfólio técnico.

## Problema resolvido

Feedbacks chegam por canais diferentes e normalmente ficam dispersos, o que dificulta identificar reclamações recorrentes, acompanhar urgências e medir a percepção dos clientes. O InSight reúne essas informações, classifica o sentimento e permite que a equipe consulte indicadores e histórico em uma única interface.

## Funcionalidades

- Landing page responsiva.
- Login, renovação de sessão e logout com Supabase Auth.
- Cadastro de funcionários com CNPJ, token da empresa e confirmação por e-mail.
- Recuperação e redefinição de senha.
- Isolamento de feedbacks por empresa.
- Cadastro e listagem de feedbacks.
- Dashboard com indicadores e filtros de período.
- Gráficos de sentimentos, volume diário e comparativo mensal.
- Histórico com busca.
- Classificação de sentimento, categoria, urgência e resumo com Gemini.
- Fallback local quando a análise textual por IA está indisponível.
- Sugestão de resposta para feedbacks neutros ou negativos.
- Estrutura de webhook, recepção de texto/áudio e envio pela WhatsApp Cloud API.
- Envio de e-mail por Brevo API ou SMTP.
- Estados de carregamento, ausência de dados e falhas de integração.

## Tecnologias

| Camada | Tecnologias |
|---|---|
| Frontend | HTML5, CSS3, JavaScript, Chart.js |
| Backend | Python, FastAPI, Uvicorn, Pydantic |
| Banco e autenticação | Supabase, PostgreSQL, Row Level Security |
| Inteligência artificial | Google Gemini via `google-genai` |
| Mensageria | WhatsApp Cloud API |
| E-mail | Brevo API e SMTP/STARTTLS |
| Testes | `unittest`, mocks, TestClient e Node.js para validações JavaScript |

## Demonstração

As telas abaixo foram registradas durante a execução do sistema. A relação completa das imagens está em [screenshots/README.md](screenshots/README.md).

### Dashboard e comparativo mensal

![Dashboard e análise mensal do InSight](screenshots/07-dashboard.png)

O painel reúne indicadores de volume, distribuição de sentimentos, evolução por período, ações recomendadas e um resumo comparativo do mês selecionado.

### Gerenciamento de feedbacks

![Gerenciamento de feedbacks do InSight](screenshots/08-feedbacks.png)

Os feedbacks são organizados por sentimento, status, canal, categoria e prioridade, com filtros e acesso às ações de análise e resposta.

### Análise com inteligência artificial

![Detalhes e análise de feedback pela IA](screenshots/09-detalhe-feedback.png)

A visualização detalhada apresenta a mensagem recebida, sua classificação, prioridade e o resumo produzido pela integração de IA ou pelo fallback identificado pelo sistema.

### Histórico de mensagens

![Histórico de mensagens do InSight](screenshots/10-Historico.png)

O histórico permite localizar registros por cliente, telefone ou conteúdo e acompanhar o status do atendimento.

### Painel de controle

![Painel de controle do InSight](screenshots/11-painel-de-controle.png)

O painel operacional mostra o estado observado das integrações no ambiente da captura, feedbacks urgentes e um espaço para registrar próximos passos da equipe.

### Acesso ao sistema

![Landing page do InSight](screenshots/01-landing-page.png)

A landing page apresenta o fluxo de avaliação para o cliente e o acesso reservado aos funcionários.

![Login do InSight](screenshots/02-login.png)

O login utiliza o fluxo de autenticação configurado com Supabase Auth. Também existem telas de cadastro, recuperação e redefinição de senha documentadas na pasta de screenshots.

### Versão responsiva

![Landing page responsiva do InSight](screenshots/03-landing-mobile.png)

A interface pública também foi preparada para navegação em telas menores.

## Estrutura

```text
.
├── backend/                  # API FastAPI e serviços externos
│   ├── database/
│   ├── services/
│   ├── .env.example
│   ├── main.py
│   └── requirements.txt
├── frontend/                 # Aplicação web estática
│   ├── assets/
│   ├── css/
│   ├── js/
│   └── index.html
├── supabase/                 # Schema, correções, RLS e seed fictício
├── tests/                    # Testes automatizados sem chamadas externas reais
├── docs/                     # Arquitetura, segurança e material de portfólio
├── screenshots/              # Capturas revisadas do sistema
├── .env.example              # Modelo de configuração local
├── .gitignore
├── CONTRIBUTING.md
├── LICENSE
└── README.md
```

`deploy/frontend`, `netlify.toml` e `render.yaml` são artefatos legados de preparação de hospedagem. Eles foram mantidos, mas não são necessários para executar o projeto localmente.

## Pré-requisitos

- Python 3.14 ou versão compatível com as dependências fixadas.
- Node.js para executar as validações automatizadas do JavaScript.
- Um projeto Supabase próprio para testar autenticação e persistência reais.
- Credenciais próprias para as integrações externas que desejar validar.

## Instalação

No PowerShell:

```powershell
git clone https://github.com/k1kok/insight-feedback-analytics.git
cd insight-feedback-analytics
python -m venv backend/venv
backend\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r backend/requirements.txt
```

No Linux ou macOS, ative o ambiente com:

```bash
source backend/venv/bin/activate
```

## Configuração do ambiente

Copie o exemplo para o local lido pelo backend:

```powershell
Copy-Item .env.example backend/.env
```

Edite `backend/.env` com suas próprias credenciais. Esse arquivo é ignorado pelo Git. Nunca coloque chaves privadas no frontend, em commits, issues ou screenshots.

Variáveis essenciais para os fluxos com banco e autenticação:

```env
SUPABASE_URL=https://seu-projeto.supabase.co
SUPABASE_ANON_KEY=sua-chave-anonima
SUPABASE_SERVICE_ROLE_KEY=sua-chave-service-role
CADASTRO_CODIGO_SECRET=gere-uma-chave-aleatoria-longa
FRONTEND_URL=http://127.0.0.1:5500
PORT=8010
```

As demais variáveis estão documentadas no [`.env.example`](.env.example). Para preparar o banco, revise e execute manualmente os scripts em `supabase/` no seu próprio projeto. Nenhum script é executado automaticamente.

## Iniciar o backend

Com o ambiente virtual ativo:

```powershell
Set-Location backend
python -m uvicorn main:app --host 127.0.0.1 --port 8010 --reload
```

Endereços locais:

- API: `http://127.0.0.1:8010`
- Saúde: `http://127.0.0.1:8010/health`
- Documentação interativa: `http://127.0.0.1:8010/docs`

O endpoint `/health` não depende de Supabase, Gemini, Meta ou Brevo.

## Abrir o frontend

Em outro terminal, a partir da raiz:

```powershell
python -m http.server 5500 --directory frontend
```

Acesse `http://127.0.0.1:5500`. O frontend seleciona automaticamente o backend local em `http://127.0.0.1:8010`.

## Executar os testes

Com as dependências instaladas e sem alterar o `.env` real:

```powershell
backend\venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -v
```

Os testes automatizados usam mocks para Supabase, Gemini, Meta e Brevo. Eles não devem enviar e-mails, mensagens ou dados para serviços reais.

## Status das integrações

| Integração | Status validado | Observação |
|---|---|---|
| Supabase | Implementada; testes com mocks aprovados | Persistência e Auth reais exigem projeto e credenciais próprias |
| Gemini | Implementada; contrato, fallback e erros testados | Chamada real não validada nesta preparação |
| Brevo/SMTP | Implementada; transporte e falhas testados com mocks | Entrega real depende de remetente e credenciais próprias |
| WhatsApp Cloud API | Implementada e testada com mocks | Envio real depende da liberação da conta Meta; conta usada no desenvolvimento registrou bloqueio `131031` |
| Dashboard | Testes de dados e JavaScript aprovados | Dados reais dependem do Supabase configurado |

## Segurança

- `.env` e arquivos equivalentes estão ignorados.
- A Service Role do Supabase é usada somente no backend.
- O frontend não contém chaves administrativas.
- CORS aceita apenas origens explícitas.
- RLS e privilégios mínimos são definidos nos scripts do Supabase.
- Logs mascaram e-mails, telefones e identificadores do WhatsApp.
- Rotas de diagnóstico ficam desabilitadas por padrão.
- Envio externo pelo WhatsApp fica desabilitado por padrão.

Veja detalhes em [docs/SEGURANCA.md](docs/SEGURANCA.md).

## Limitações conhecidas

- Integrações reais não funcionam sem credenciais próprias e configuração manual nos provedores.
- O envio do WhatsApp depende da aprovação comercial da Meta.
- A análise de áudio depende do acesso à mídia da Meta, Gemini e FFmpeg.
- O cadastro por e-mail depende do schema do Supabase e de Brevo/SMTP.
- O frontend usa JavaScript sem framework e mantém parte da navegação em uma página única.
- As telas internas exibidas representam o estado do ambiente usado nas capturas, não uma garantia de disponibilidade contínua das integrações externas.

## Próximas melhorias

- Modularizar `backend/main.py` em routers e camadas de domínio.
- Adicionar migrações versionadas do banco.
- Criar testes end-to-end em ambiente isolado.
- Adicionar paginação e filtros no backend.
- Migrar tokens do navegador para cookies `HttpOnly` quando frontend e backend puderem compartilhar uma estratégia segura de domínio.
- Incluir observabilidade estruturada sem dados pessoais.
- Revisar acessibilidade com testes automatizados.

## Documentação

- [Arquitetura](docs/ARQUITETURA.md)
- [Segurança](docs/SEGURANCA.md)
- [Execução local](docs/EXECUCAO_LOCAL.md)
- [Textos para portfólio e entrevistas](docs/PORTFOLIO.md)
- [Auditoria inicial](docs/AUDITORIA_INICIAL.md)

## Autores

O InSight foi desenvolvido como Trabalho de Conclusão de Curso do curso Técnico em Informática para Internet, com desenvolvimento e colaboração na construção do projeto.

### Kaiky bruno martins

**Função:** Desenvolvedor Full Stack e responsável técnico pelo projeto.

Atuação no desenvolvimento do frontend e backend, integração com banco
de dados e APIs externas, autenticação, análise de feedbacks com
inteligência artificial, testes, correções e preparação do sistema para
publicação e portfólio.

GitHub: [@k1kok](https://github.com/k1kok)

###  Ana lucia pereira

**Função:** Designer de Interface e colaborador(a) de Frontend.

Atuação na prototipagem e definição do design inicial do InSight, contribuindo para a estrutura visual, organização das telas e experiência do usuário, além de colaborar na implementação e nos ajustes do frontend.

GitHub: [@Ana-Lucia-Pereira](https://github.com/Ana-Lucia-Pereira)

## Licença

Distribuído sob a licença MIT. Consulte [LICENSE](LICENSE).
