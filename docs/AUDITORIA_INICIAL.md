# Auditoria inicial

Data: 16 de julho de 2026.

## Raiz confirmada

Raiz do próprio repositório (`<workspace>/projeto_InSight`).

A raiz foi confirmada pela presença conjunta do repositório Git, backend, frontend, scripts SQL, testes e configurações históricas.

## Estrutura encontrada

- Backend FastAPI em `backend/`.
- Frontend estático em `frontend/`.
- Scripts de banco em `supabase/` e `backend/supabase_feedbacks.sql`.
- Testes em `tests/`.
- Pacote histórico do frontend em `deploy/frontend/`.
- Configurações históricas `netlify.toml` e `render.yaml`.
- Backups, ZIPs, ambiente virtual, logs e caches locais ignorados.

## Segurança inicial

- `backend/.env` existia, estava ignorado e não era rastreado.
- Nenhum `.env` real constava no histórico Git local.
- A busca de alta confiança não encontrou chaves Google, Meta, Brevo, Supabase secret, JWT, chave privada ou URL com credencial nos arquivos rastreados nem nos blobs do histórico.
- O `.env.example` existia apenas no backend e usava valores vazios.
- A documentação antiga continha caminhos absolutos do Windows.
- Logs do WhatsApp exibiam telefone e identificadores completos em alguns fluxos.

## Funcionalidades identificadas

Landing page, login, cadastro, confirmação por e-mail, recuperação de senha, sessão, dashboard, gráficos, filtros, feedbacks, histórico, IA textual/áudio, Brevo/SMTP, webhook e envio/programação de WhatsApp.

## Riscos observados

- Arquivo principal do backend grande e com múltiplas responsabilidades.
- Dependência de credenciais e configuração manual em quatro provedores externos.
- Tabelas operacionais do WhatsApp sem RLS explícita no script original.
- URL de recuperação fixa em um domínio de hospedagem.
- Script histórico de pacote do frontend incompleto para recuperação de senha.
- Backups e arquivos compactados presentes fisicamente, embora ignorados.

## Estado inicial dos testes

Foram executados 114 testes automatizados, todos aprovados. As integrações externas foram simuladas; nenhum resultado foi interpretado como validação de credencial ou serviço real.

## Estado Git anterior

- Branch: `main`.
- Remoto: `origin`.
- Mudanças preexistentes: remoção de `.gitattributes` e alteração de `render.yaml`.
- Essas mudanças foram preservadas e não foram atribuídas à preparação de portfólio.
