-- ============================================================
-- InSight - Dados opcionais e claramente identificados como DEMO
-- Execute somente se desejar preparar uma apresentacao.
-- Este arquivo nao cria usuarios em auth.users.
-- Nao substitui empresas ou feedbacks existentes.
-- ============================================================

-- 1. Empresa demonstrativa opcional.
insert into public.empresas (
  nome,
  cnpj,
  token_cadastro,
  status
)
select
  '[DEMO] Empresa InSight',
  '99999999000199',
  'DEMO-INSIGHT-2026',
  'ativa'
where not exists (
  select 1
  from public.empresas
  where cnpj = '99999999000199'
);

-- 2. Feedbacks demonstrativos opcionais.
-- Cada mensagem e inserida apenas uma vez.
insert into public.feedbacks (
  empresa_id,
  cliente,
  telefone,
  mensagem,
  tipo,
  sentimento,
  origem,
  data
)
select
  empresa.id,
  '[DEMO] Cliente Positivo',
  '5531999990001',
  '[DEMO] Atendimento rapido e muito atencioso.',
  'texto',
  'positivo',
  'demonstracao',
  now() - interval '2 hours'
from public.empresas empresa
where empresa.cnpj = '99999999000199'
  and not exists (
    select 1 from public.feedbacks
    where origem = 'demonstracao'
      and mensagem = '[DEMO] Atendimento rapido e muito atencioso.'
  );

insert into public.feedbacks (
  empresa_id,
  cliente,
  telefone,
  mensagem,
  tipo,
  sentimento,
  origem,
  data
)
select
  empresa.id,
  '[DEMO] Cliente Neutro',
  '5531999990002',
  '[DEMO] Gostaria de confirmar o prazo de retorno.',
  'texto',
  'neutro',
  'demonstracao',
  now() - interval '1 hour'
from public.empresas empresa
where empresa.cnpj = '99999999000199'
  and not exists (
    select 1 from public.feedbacks
    where origem = 'demonstracao'
      and mensagem = '[DEMO] Gostaria de confirmar o prazo de retorno.'
  );

insert into public.feedbacks (
  empresa_id,
  cliente,
  telefone,
  mensagem,
  tipo,
  sentimento,
  origem,
  data
)
select
  empresa.id,
  '[DEMO] Cliente Negativo',
  '5531999990003',
  '[DEMO] O atendimento demorou mais do que o esperado.',
  'texto',
  'negativo',
  'demonstracao',
  now() - interval '30 minutes'
from public.empresas empresa
where empresa.cnpj = '99999999000199'
  and not exists (
    select 1 from public.feedbacks
    where origem = 'demonstracao'
      and mensagem = '[DEMO] O atendimento demorou mais do que o esperado.'
  );

-- Para testar cadastro pela interface:
-- CNPJ: 99.999.999/0001-99
-- Token: DEMO-INSIGHT-2026
-- Use um e-mail de teste novo e remova-o depois da apresentacao, se desejar.

