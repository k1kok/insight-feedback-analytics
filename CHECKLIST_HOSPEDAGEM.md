# Checklist de hospedagem do InSight

## Preparacao local

- [ ] Backup `projeto_InSight_backup_antes_etapa2.zip` preservado fora da pasta principal
- [ ] Testes locais aprovados
- [ ] Nove JavaScripts aprovados no `node --check`
- [ ] Compilacao Python aprovada
- [ ] Repositorio preparado
- [ ] `.gitignore` revisado
- [ ] Segredos removidos do repositorio e do pacote frontend
- [ ] `.env` real mantido somente em ambiente privado

## Backend Render

- [ ] Backend publicado no Render
- [ ] Root Directory configurado como `backend`
- [ ] Build command confirmado
- [ ] Start command confirmado com `$PORT`
- [ ] `/health` aprovado
- [ ] `/docs` verificado
- [ ] Variaveis Supabase cadastradas
- [ ] Variaveis SMTP cadastradas
- [ ] Variaveis Gemini cadastradas
- [ ] Variaveis WhatsApp cadastradas
- [ ] `WHATSAPP_SEND_ENABLED=false`
- [ ] `WHATSAPP_SEND_RESPONSES=false` para modo somente recebimento
- [ ] `ENABLE_DEBUG_ROUTES=false`
- [ ] `WHATSAPP_VERIFY_SIGNATURE=false` na publicacao inicial
- [ ] URL real do Render copiada

## Frontend Netlify

- [ ] URL real do Render colocada em `PRODUCTION_API_URL`
- [ ] Pasta `deploy/frontend` gerada novamente
- [ ] Pacote verificado sem `.env`, segredos, Python, SQL, logs ou ZIPs
- [ ] Frontend publicado no Netlify
- [ ] URL real do Netlify copiada
- [ ] Nome do site ajustado, se desejado
- [ ] `index.html`, `#login`, `#cadastro` e `#dashboard` testados
- [ ] Console e Rede sem erros inesperados

## Conexao dos servicos

- [ ] URL do Netlify cadastrada em `FRONTEND_URL` no Render
- [ ] CORS atualizado sem usar `*`
- [ ] Render reiniciado ou republicado depois do CORS
- [ ] Frontend nao chama `127.0.0.1` em producao

## Testes hospedados

- [ ] Login invalido testado
- [ ] Login valido testado
- [ ] Sessao e atualizacao da pagina testadas
- [ ] Cadastro testado uma unica vez com e-mail controlado
- [ ] SMTP testado uma unica vez
- [ ] Supabase e isolamento por empresa testados
- [ ] Gemini e fallback testados
- [ ] Feedbacks e dashboard testados
- [ ] Analise da IA testada
- [ ] Botao Responder testado
- [ ] Logout testado

## Entrega

- [ ] WhatsApp automatico mantido desabilitado
- [ ] Rotas de debug desabilitadas
- [ ] Limitacao comercial da Meta documentada
- [ ] Credenciais removidas de capturas e relatorios
- [ ] Apresentacao final preparada
