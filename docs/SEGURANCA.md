# Segurança

## Segredos

Credenciais ficam somente em `backend/.env` no ambiente local ou no gerenciador de segredos do provedor. O arquivo é ignorado pelo Git. `.env.example` contém apenas valores fictícios.

Nunca versionar:

- `SUPABASE_SERVICE_ROLE_KEY`;
- senhas e tokens do Supabase;
- `GEMINI_API_KEY`;
- `BREVO_API_KEY` ou senha SMTP;
- tokens e App Secret da Meta;
- senhas de usuários;
- dumps de banco, logs ou screenshots com dados pessoais.

Se um segredo entrar em um commit, removê-lo do arquivo não é suficiente: a credencial deve ser revogada e o histórico precisa ser saneado antes da publicação.

## Chaves do Supabase

`SUPABASE_ANON_KEY` identifica o projeto e participa de fluxos de autenticação, mas continua sendo configurada no backend neste projeto. `SUPABASE_SERVICE_ROLE_KEY` ignora RLS e é estritamente privada. Ela nunca deve aparecer em JavaScript público.

## RLS e separação por empresa

Os scripts SQL habilitam RLS, removem privilégios amplos e definem leitura por `auth.uid()` nas tabelas centrais. O backend também extrai `empresa_id` do usuário autenticado em vez de aceitar esse identificador do corpo enviado pelo navegador.

Antes de usar outro projeto Supabase:

1. revisar os scripts SQL;
2. fazer backup do banco;
3. executar em ambiente de desenvolvimento;
4. confirmar políticas com usuários de duas empresas diferentes;
5. nunca desabilitar RLS para contornar um erro.

## Logs

E-mails, telefones e IDs do WhatsApp são mascarados. Corpos brutos de erro de provedores não devem ser registrados, pois podem conter dados de clientes ou detalhes internos.

## Conta e dados de demonstração

Para screenshots, usar um projeto Supabase separado, usuário exclusivo e dados com prefixo `[DEMO]`. O seed `supabase/dados_teste.sql` não cria usuário nem token público. Não executar no banco real sem revisão explícita.

## Checklist antes de publicar no GitHub

- Confirmar que `git status --short` não lista `.env`, logs, ZIPs ou ambiente virtual.
- Executar a suíte automatizada.
- Executar `git diff --check`.
- Buscar padrões de chaves no conteúdo rastreado e no histórico.
- Revisar imagens manualmente.
- Verificar que o remoto não contém um histórico antigo com credenciais.
- Conferir o conjunto exato com `git diff --cached --name-status` antes do commit.
