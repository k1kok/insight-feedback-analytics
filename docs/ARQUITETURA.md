# Arquitetura do InSight

## Visão geral

O InSight usa um frontend estático em HTML, CSS e JavaScript e uma API FastAPI. O navegador nunca acessa chaves administrativas: autenticação, persistência e integrações externas passam pelo backend.

```text
Navegador
  └─ frontend/
       └─ HTTP + Bearer token
            └─ FastAPI (backend/main.py)
                 ├─ Supabase Auth e PostgreSQL
                 ├─ Gemini
                 ├─ Brevo/SMTP
                 └─ WhatsApp Cloud API
```

## Frontend → backend

`frontend/js/config.js` escolhe `http://127.0.0.1:8010` quando a interface está em `localhost` ou `127.0.0.1`. `frontend/js/api.js` centraliza URLs, timeouts, mensagens de erro, renovação de sessão e cabeçalho `Authorization`.

Os módulos restantes cuidam de autenticação, feedbacks, histórico, mensagens, dashboard, recuperação de senha e painel do WhatsApp. O estado da interface fica em `window.AppState`.

## Autenticação

1. O usuário envia e-mail e senha ao backend.
2. O backend usa a chave anônima para autenticar no Supabase Auth.
3. O UUID do Auth é relacionado a `public.funcionarios`.
4. O funcionário aponta para uma empresa.
5. O backend devolve a sessão e os dados mínimos do usuário.
6. Rotas privadas validam o Bearer token e recuperam novamente o vínculo do funcionário.

O cadastro de funcionário exige CNPJ e token da empresa. Um código temporário é armazenado apenas como hash, enviado por e-mail e marcado como utilizado após a confirmação.

## Feedbacks e dashboard

As rotas de feedback sempre obtêm o `empresa_id` da sessão autenticada. A listagem filtra por essa empresa, e o frontend calcula indicadores, séries temporais, sentimentos e comparativo mensal a partir da resposta.

O comparativo mensal usa a chave `AAAA-MM`, evitando misturar o mesmo mês de anos diferentes. Quando um mês é selecionado, somente os dados daquela chave alimentam o gráfico específico.

## Inteligência artificial

`backend/services/gemini_service.py` envia texto ou áudio ao Gemini usando resposta estruturada. O resultado normaliza sentimento, categoria, urgência, resumo e sugestão de resposta.

Se a análise textual não puder ser executada, um fallback local classifica o conteúdo de forma limitada e identifica `ia_modelo=fallback`. O fallback não representa uma chamada bem-sucedida ao Gemini.

## E-mail

`backend/services/email_service.py` escolhe Brevo API ou SMTP conforme `EMAIL_TRANSPORT`. Os dois caminhos usam timeout, validação de destinatário e erros controlados. Logs mostram apenas e-mail mascarado.

## WhatsApp

O webhook possui uma rota GET para verificação e uma rota POST para eventos. O fluxo:

1. valida a assinatura quando habilitada;
2. extrai texto ou referência de áudio;
3. evita processar mensagens duplicadas;
4. identifica a empresa configurada;
5. analisa o feedback;
6. salva no Supabase;
7. prepara uma resposta;
8. envia somente quando todos os controles permitem.

`WHATSAPP_SEND_ENABLED=false` e `WHATSAPP_SEND_RESPONSES=false` impedem envio externo por padrão. Uma falha na Meta não remove o feedback salvo.

## Entidades principais

| Entidade | Responsabilidade |
|---|---|
| `empresas` | Organização dona dos dados |
| `funcionarios` | Usuário vinculado ao UUID do Supabase Auth e a uma empresa |
| `feedbacks` | Mensagem, sentimento, análise, origem e data |
| `cadastro_email_codigos` | Hash temporário de confirmação de cadastro |
| `clientes` | Contato do canal WhatsApp |
| `whatsapp_sessoes` | Estado do fluxo conversacional |
| `mensagens_programadas` | Fila de mensagens futuras |
| `whatsapp_envios` | Registro de tentativas e resultado de envio |

## Isolamento por empresa

O backend filtra consultas pelo `empresa_id` do funcionário autenticado. Os scripts em `supabase/correcoes.sql` habilitam RLS nas tabelas centrais, e `supabase/whatsapp_ia_programacao.sql` protege tabelas operacionais para acesso exclusivo do backend com Service Role.

RLS é uma segunda barreira; ela não substitui a validação do backend.
