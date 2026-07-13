# Deploy manual do InSight — Netlify e Render

Este guia prepara a publicação sem incluir segredos no repositório ou no frontend. As URLs públicas ainda não existem; substitua somente os placeholders indicados depois que Render e Netlify fornecerem os endereços reais.

## Visão geral

- Frontend de desenvolvimento: `frontend/`
- Pacote gerado para Netlify: `deploy/frontend/`
- Backend FastAPI: `backend/`
- Configuração Render: `render.yaml`
- Configuração Netlify por repositório: `netlify.toml`
- Banco: Supabase externo; nenhum banco local é necessário no Render.
- WhatsApp: integração implementada, com envio externo desabilitado.

## Parte A — Teste local

1. Abra no VS Code a pasta principal `projeto_InSight`.
2. Inicie o backend no PowerShell:

```powershell
Set-Location "C:\Users\KAIKY\OneDrive\Documentos\insight tcc\projeto_InSight_extracted\projeto_InSight\backend"
.\venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8010
```

3. Abra `frontend/index.html` com Live Server. URL esperada:

```text
http://127.0.0.1:5500/frontend/index.html
```

4. Verifique:

```text
http://127.0.0.1:8010/health
http://127.0.0.1:8010/docs
```

5. No navegador, abra as ferramentas de desenvolvedor e confirme que não existem erros no Console ou requisições 404 na aba Rede.
6. Execute os testes:

```powershell
Set-Location "C:\Users\KAIKY\OneDrive\Documentos\insight tcc\projeto_InSight_extracted\projeto_InSight"
.\backend\venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -v
```

7. Para desligar o backend, volte ao terminal que executa o Uvicorn e pressione `Ctrl+C`.

## Parte B — Publicar o backend no Render

### Pelo Blueprint `render.yaml`

1. Entre ou crie uma conta no Render.
2. Coloque o projeto em um repositório privado ou público sem `.env`, ZIPs, backups ou credenciais.
3. No Render, escolha **New > Blueprint** e selecione o repositório.
4. O Render localizará `render.yaml` na raiz.
5. Confira os valores:

```text
Runtime: Python
Root Directory: backend
Build Command: pip install -r requirements.txt
Start Command: python -m uvicorn main:app --host 0.0.0.0 --port $PORT
Health Check Path: /health
```

6. Cadastre no painel os valores marcados como `sync: false`. Nunca cole esses valores em arquivos do projeto.
7. Faça o deploy manualmente.
8. Copie a URL pública fornecida pelo Render. Não invente ou antecipe essa URL.
9. Teste:

```text
https://URL-REAL-DO-RENDER/health
https://URL-REAL-DO-RENDER/docs
```

10. Se houver falha, consulte **Logs** no serviço. Não copie tokens ou senhas para chamados, relatórios ou capturas de tela.
11. Para atualizar o backend depois, envie as mudanças ao repositório e acione **Manual Deploy > Deploy latest commit**, ou use o mecanismo de atualização configurado no serviço.

### Versão do Python

`backend/.python-version` fixa Python `3.14.4`, a mesma versão usada na validação local. O backend não depende da pasta `venv` no Render.

### Variáveis do Render

#### Aplicação, cadastro e CORS

| Variável | Uso | Configuração inicial |
|---|---|---|
| `PORT` | Porta atribuída pelo Render | Automática; não cadastrar manualmente |
| `FRONTEND_URL` | Origem exata do Netlify | Cadastrar depois de obter a URL |
| `CORS_ALLOW_ORIGINS` | Origens extras exatas, separadas por vírgula | Opcional; não usar `*` |
| `CADASTRO_CODIGO_SECRET` | HMAC dos códigos de cadastro | Gerada pelo Blueprint |
| `CADASTRO_CODIGO_MINUTOS` | Validade do código | `15` |
| `JWT_SECRET` | Fallback legado do segredo de cadastro | Opcional se `CADASTRO_CODIGO_SECRET` estiver definido |

`FRONTEND_URL` pode receber uma origem. Origens adicionais devem ser colocadas em `CORS_ALLOW_ORIGINS`, separadas por vírgula e sem barra final. Para preview do Netlify, use somente a URL exata necessária; não use curingas.

#### Supabase

| Variável | Obrigatória | Observação |
|---|---:|---|
| `SUPABASE_URL` | Sim | URL pública do projeto |
| `SUPABASE_ANON_KEY` | Sim | Chave pública usada pelo backend para autenticação do usuário |
| `SUPABASE_SERVICE_ROLE_KEY` | Sim | Exclusiva do backend; nunca colocar no Netlify |

O Supabase permanece externo. O Render não precisa de PostgreSQL local. Depois da publicação, valide login e listagem por empresa. Erros 401 indicam sessão/credencial; 400 ou 406 em consultas podem indicar coluna, schema ou RLS incompatível. Verifique os logs e as políticas sem desabilitar RLS.

#### Gemini

| Variável | Configuração |
|---|---|
| `GEMINI_API_KEY` | Segredo no Render |
| `GEMINI_MODEL` | `gemini-2.5-flash` |
| `GEMINI_ENABLED` | `true` |
| `ENABLE_AUDIO_ANALYSIS` | `true` se áudio for demonstrado |
| `MAX_WHATSAPP_AUDIO_MB` | `16` |

A análise textual usa timeout de 30 segundos. Consulta e download de mídia usam limites próprios de 20 e 60 segundos. Falhas, timeout, HTTP 429, 500 ou 503 usam fallback quando o conteúdo permite. O backend inicia mesmo sem Gemini; nesse caso a análise textual utiliza fallback.

#### SMTP

| Variável | Configuração |
|---|---|
| `SMTP_HOST` | Host do provedor |
| `SMTP_PORT` | Normalmente `587` |
| `SMTP_USER` | Usuário SMTP |
| `SMTP_PASSWORD` | Senha ou chave de aplicativo |
| `SMTP_FROM` | Endereço remetente |
| `SMTP_FROM_NAME` | `InSight` |

O serviço usa STARTTLS e timeout de 20 segundos. Confirme que o provedor aceita conexões originadas do Render. Faça somente um envio controlado depois da publicação e verifique os logs sem expor a senha. `/teste-email` deve permanecer bloqueado por `ENABLE_DEBUG_ROUTES=false`.

#### WhatsApp e Meta

| Variável | Configuração inicial |
|---|---|
| `WHATSAPP_VERIFY_TOKEN` | Segredo no Render |
| `WHATSAPP_ACCESS_TOKEN` | Segredo no Render |
| `WHATSAPP_PHONE_NUMBER_ID` | ID configurado na Meta |
| `WHATSAPP_BUSINESS_ACCOUNT_ID` | ID configurado na Meta |
| `WHATSAPP_API_VERSION` | `v25.0` |
| `WHATSAPP_SEND_ENABLED` | **`false`** |
| `WHATSAPP_SEND_RESPONSES` | **`false`** para modo somente recebimento |
| `WHATSAPP_SEND_MODE` | `mock` |
| `WHATSAPP_AUTO_REPLY` | `true` |
| `WHATSAPP_VERIFY_SIGNATURE` | **`false`** inicialmente |
| `META_APP_SECRET` | Segredo, necessário antes de validar assinatura |
| `EMPRESA_ID_DEFAULT` | UUID da empresa do webhook |
| `ENABLE_DEBUG_ROUTES` | **`false`** |

Na primeira publicação, mantenha obrigatoriamente:

```env
WHATSAPP_SEND_ENABLED=false
WHATSAPP_SEND_RESPONSES=false
ENABLE_DEBUG_ROUTES=false
WHATSAPP_VERIFY_SIGNATURE=false
```

Com debug desabilitado, `/teste-email`, `/ia/testar`, `/teste/audio`, `/whatsapp/simular-conversa` e `/debug/env-whatsapp` retornam 404 antes de executar serviços. `/docs` permanece disponível nesta etapa; poderá ser desabilitado futuramente.

## Parte C — Configurar o frontend

Depois que o Render fornecer a URL real, edite somente:

```text
frontend/js/config.js
```

Substitua:

```javascript
const PRODUCTION_API_URL = "COLOCAR_URL_DO_RENDER_AQUI";
```

por uma URL HTTPS real, sem barra final:

```javascript
const PRODUCTION_API_URL = "https://URL-REAL-FORNECIDA-PELO-RENDER";
```

Não altere `LOCAL_API_URL`. Em `localhost` ou `127.0.0.1`, o frontend usa `http://127.0.0.1:8010`. Em qualquer outro host, ele usa exclusivamente `PRODUCTION_API_URL`. Se o placeholder permanecer, o frontend exibe erro amigável e não tenta acessar o computador do visitante.

Regere o pacote:

```powershell
Set-Location "C:\Users\KAIKY\OneDrive\Documentos\insight tcc\projeto_InSight_extracted\projeto_InSight"
.\scripts\gerar_deploy_frontend.ps1
```

Se o script avisar que o placeholder permanece, não publique ainda. O desenvolvimento continua sempre em `frontend/`; nunca edite `deploy/frontend/` manualmente.

## Parte D — Publicar no Netlify

### Deploy manual

Arraste exatamente esta pasta para o Netlify:

```text
C:\Users\KAIKY\OneDrive\Documentos\insight tcc\projeto_InSight_extracted\projeto_InSight\deploy\frontend
```

1. Entre no Netlify.
2. Escolha o deploy manual por arrastar pasta.
3. Envie `deploy/frontend`, não a pasta raiz e não `frontend-backup-*`.
4. Aguarde a URL real do site.
5. Opcionalmente, altere o nome em **Project configuration > General > Project details**.
6. Teste `/`, `/#login`, `/#cadastro` e `/#dashboard`.
7. Abra Console e Rede e confirme ausência de 404 e de chamadas para `127.0.0.1`.

### Deploy pelo repositório

O único `netlify.toml` fica na raiz e define `deploy/frontend` como diretório de publicação. Gere o pacote antes de enviar a atualização ao repositório.

Para atualizar o frontend depois: altere os arquivos em `frontend`, gere novamente `deploy/frontend` e faça novo deploy manual ou envie a alteração ao repositório.

## Parte E — Conectar Netlify e Render

1. Publique o Render e copie sua URL.
2. Coloque essa URL em `PRODUCTION_API_URL` no frontend principal.
3. Gere novamente `deploy/frontend` e publique no Netlify.
4. Copie a URL real do Netlify.
5. No Render, defina `FRONTEND_URL` com essa origem exata, sem barra final.
6. Se necessário, adicione uma URL extra exata em `CORS_ALLOW_ORIGINS`.
7. Faça restart/redeploy do Render para carregar o novo CORS.
8. Teste login inválido, login válido, restauração da sessão, feedbacks e dashboard.

O CORS nunca deve usar `*` junto com credenciais. As origens locais `http://127.0.0.1:5500` e `http://localhost:5500` permanecem liberadas para desenvolvimento.

## Parte F — Testes depois da hospedagem

- [ ] `GET /health` retorna 200 sem depender de Gemini, SMTP ou Meta.
- [ ] `/docs` abre.
- [ ] Login inválido retorna mensagem amigável.
- [ ] Login válido abre o dashboard.
- [ ] Atualizar a página preserva ou renova uma sessão válida.
- [ ] Sessão inválida volta ao login.
- [ ] Cadastro valida CNPJ e token.
- [ ] Um único teste SMTP entrega o código.
- [ ] Supabase lista somente dados da empresa autenticada.
- [ ] Gemini analisa um feedback controlado ou utiliza fallback.
- [ ] Feedbacks, gráficos e análise da IA carregam.
- [ ] Botão Responder abre `wa.me` sem usar a Cloud API.
- [ ] Logout remove a sessão.

Classifique como “não testado” qualquer item que dependa de credencial não disponível.

## Parte G — WhatsApp

A integração Cloud API, webhook, processamento e preparação de resposta estão implementados. O envio real continua bloqueado pela conta comercial da Meta e deve permanecer desabilitado no primeiro deploy.

O botão **Responder** usa `https://wa.me/NUMERO` no navegador do atendente e continua disponível independentemente do envio automático.

Somente depois da verificação comercial:

1. configure e valide `META_APP_SECRET`;
2. habilite `WHATSAPP_VERIFY_SIGNATURE=true`;
3. confirme webhook e permissões;
4. faça teste controlado;
5. somente então avalie `WHATSAPP_SEND_MODE=meta` e `WHATSAPP_SEND_ENABLED=true`.

## Parte H — Segurança e solução de problemas

### Cabeçalhos do Netlify

`frontend/_headers` configura `nosniff`, política de referência, bloqueio de câmera/microfone/localização, proteção contra iframe, cache e CSP. A CSP permite arquivos locais e Chart.js no jsDelivr. Como a URL do Render ainda não existe e o HTML usa handlers inline, ela inclui temporariamente `https:` em `connect-src` e `'unsafe-inline'` em `script-src`. Depois da publicação, recomenda-se substituir `https:` pela origem exata do Render e migrar handlers inline antes de remover `'unsafe-inline'`.

### Frontend tenta chamar `127.0.0.1`

- Confirme que o site não está em localhost.
- Verifique `PRODUCTION_API_URL` em `frontend/js/config.js`.
- Gere novamente `deploy/frontend`.
- Limpe o cache e publique de novo.

### Erro de CORS

- Copie somente a origem do Netlify, como `https://site.netlify.app`, sem caminho ou barra final.
- Defina-a em `FRONTEND_URL`.
- Reinicie o Render.
- Não use `*`.

### 404 no Netlify

- Confirme que `_redirects` está na raiz do pacote enviado.
- Confirme que `index.html` está diretamente em `deploy/frontend`.
- Não envie a pasta `deploy` inteira.

### Render iniciando, suspenso ou lento

No plano gratuito, o serviço pode precisar inicializar antes de responder. Aguarde e teste `/health`. Consulte os logs antes de alterar código.

### Variável ausente ou erro 500

Confira os nomes no painel Render. Não registre valores. Erro 500 no cadastro geralmente indica Supabase administrativo, segredo do código ou SMTP incompletos.

### Login 401

Confirme e-mail/senha, usuário no Supabase Auth, registro correspondente em `funcionarios` e empresa ativa.

### SMTP falha

Confirme host, porta 587/STARTTLS, usuário, chave de aplicativo e remetente autorizado. Alguns provedores bloqueiam novos IPs.

### Gemini 503 ou 429

O sistema utiliza fallback. Confirme chave, modelo, cota e logs antes de repetir testes.

### Supabase 400 ou 406

Verifique colunas, relacionamento `empresa_id`, RLS e cache de schema. Não desabilite RLS como solução rápida.

### Dashboard sem dados

Confirme login, empresa associada, resposta de `/feedbacks`, período selecionado e datas dos registros.

### Cache do navegador

Faça recarga forçada, confirme o sufixo de versão dos scripts e publique novamente o pacote gerado.

## Arquivos que nunca devem ser publicados

- `.env` ou variações com segredo;
- `venv`, `.venv`, `__pycache__`, `.pyc`;
- logs e caches de teste;
- ZIPs e pastas `frontend-backup-*`;
- SQLs, testes e código Python no Netlify;
- `.vscode`, arquivos temporários e arquivos do sistema operacional;
- service role, tokens, senhas SMTP, chaves Gemini ou App Secret.

O pacote Netlify é validado automaticamente pelo script e pelos testes antes da publicação.
