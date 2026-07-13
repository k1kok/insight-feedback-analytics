-- =========================================================
-- ARQUIVO LEGADO
-- =========================================================
-- Para a configuracao atual, use nesta ordem:
--   supabase/verificacao.sql
--   supabase/correcoes.sql
--   supabase/dados_teste.sql (opcional)
--
-- Este arquivo foi mantido apenas para preservar referencias antigas.
-- Nao e mais o script recomendado para configurar o banco.

-- =========================================================
-- 1. Extensoes necessarias
-- =========================================================
create extension if not exists pgcrypto;

-- =========================================================
-- 2. Tabela oficial de feedbacks
-- Fonte unica para mensagens recebidas do WhatsApp e feedbacks
-- =========================================================
create table if not exists public.feedbacks (
  id uuid primary key default gen_random_uuid(),
  empresa_id uuid null,
  cliente text,
  telefone text,
  mensagem text not null,
  tipo text default 'texto',
  sentimento text default 'neutro',
  origem text default 'whatsapp',
  data timestamptz default now()
);

alter table public.feedbacks
  add column if not exists empresa_id uuid null;

alter table public.feedbacks
  add column if not exists cliente text;

alter table public.feedbacks
  add column if not exists telefone text;

alter table public.feedbacks
  add column if not exists mensagem text;

alter table public.feedbacks
  add column if not exists tipo text default 'texto';

alter table public.feedbacks
  add column if not exists sentimento text default 'neutro';

alter table public.feedbacks
  add column if not exists origem text default 'whatsapp';

alter table public.feedbacks
  add column if not exists data timestamptz default now();

alter table public.feedbacks
  alter column tipo set default 'texto';

alter table public.feedbacks
  alter column sentimento set default 'neutro';

alter table public.feedbacks
  alter column origem set default 'whatsapp';

alter table public.feedbacks
  alter column data set default now();

do $$
begin
  if not exists (
    select 1
    from pg_constraint
    where conname = 'feedbacks_mensagem_not_empty'
  ) and not exists (
    select 1
    from public.feedbacks
    where mensagem is null or length(trim(mensagem)) = 0
  ) then
    alter table public.feedbacks
      add constraint feedbacks_mensagem_not_empty
      check (mensagem is not null and length(trim(mensagem)) > 0);
  end if;
end $$;

-- =========================================================
-- 3. Indices uteis para dashboard
-- =========================================================
create index if not exists idx_feedbacks_data
  on public.feedbacks (data desc);

create index if not exists idx_feedbacks_empresa_data
  on public.feedbacks (empresa_id, data desc);

create index if not exists idx_feedbacks_sentimento
  on public.feedbacks (sentimento);

create index if not exists idx_feedbacks_origem
  on public.feedbacks (origem);

-- =========================================================
-- 4. Tabela oficial de empresas
-- =========================================================
create table if not exists public.empresas (
  id uuid primary key default gen_random_uuid(),
  nome text not null,
  cnpj text unique,
  token_cadastro text,
  status text default 'ativa',
  criado_em timestamptz default now()
);

alter table public.empresas
  add column if not exists nome text;

alter table public.empresas
  add column if not exists cnpj text;

alter table public.empresas
  add column if not exists token_cadastro text;

alter table public.empresas
  add column if not exists status text default 'ativa';

alter table public.empresas
  add column if not exists criado_em timestamptz default now();

do $$
begin
  if exists (
    select 1
    from information_schema.columns
    where table_schema = 'public'
      and table_name = 'empresas'
      and column_name = 'created_at'
  ) then
    alter table public.empresas alter column created_at set default now();
  end if;
end $$;

create index if not exists idx_empresas_cnpj
  on public.empresas (cnpj);

create unique index if not exists uq_empresas_cnpj
  on public.empresas (cnpj)
  where cnpj is not null;

-- =========================================================
-- 5. Tabela oficial de funcionarios
-- O backend grava em id o mesmo UUID criado no Supabase Auth.
-- =========================================================
create table if not exists public.funcionarios (
  id uuid primary key default gen_random_uuid(),
  empresa_id uuid null,
  nome text not null,
  email text unique not null,
  cargo text default 'Funcionario',
  criado_em timestamptz default now()
);

alter table public.funcionarios
  add column if not exists empresa_id uuid null;

alter table public.funcionarios
  add column if not exists nome text;

alter table public.funcionarios
  add column if not exists email text;

alter table public.funcionarios
  add column if not exists cargo text default 'Funcionario';

alter table public.funcionarios
  add column if not exists criado_em timestamptz default now();

do $$
begin
  if exists (
    select 1
    from information_schema.columns
    where table_schema = 'public'
      and table_name = 'funcionarios'
      and column_name = 'created_at'
  ) then
    alter table public.funcionarios alter column created_at set default now();
  end if;
end $$;

create index if not exists idx_funcionarios_empresa
  on public.funcionarios (empresa_id);

create index if not exists idx_funcionarios_email
  on public.funcionarios (email);

create unique index if not exists uq_funcionarios_email
  on public.funcionarios (email)
  where email is not null;

-- =========================================================
-- 6. Codigos temporarios de confirmacao de e-mail
-- A senha nunca e salva nesta tabela. Somente o hash do codigo.
-- =========================================================
create table if not exists public.cadastro_email_codigos (
  id uuid primary key default gen_random_uuid(),
  email text not null,
  codigo_hash text not null,
  criado_em timestamptz default now(),
  expira_em timestamptz not null,
  usado boolean default false
);

alter table public.cadastro_email_codigos
  add column if not exists email text;

alter table public.cadastro_email_codigos
  add column if not exists codigo_hash text;

alter table public.cadastro_email_codigos
  add column if not exists criado_em timestamptz default now();

alter table public.cadastro_email_codigos
  add column if not exists expira_em timestamptz;

alter table public.cadastro_email_codigos
  add column if not exists usado boolean default false;

do $$
begin
  if not exists (
    select 1
    from public.cadastro_email_codigos
    where email is null or codigo_hash is null or expira_em is null
  ) then
    alter table public.cadastro_email_codigos
      alter column email set not null,
      alter column codigo_hash set not null,
      alter column expira_em set not null;
  end if;
end $$;

create index if not exists idx_cadastro_email_codigos_email_criado
  on public.cadastro_email_codigos (email, criado_em desc);

create index if not exists idx_cadastro_email_codigos_pendentes
  on public.cadastro_email_codigos (email, usado, expira_em);

-- =========================================================
-- 7. Dados de teste e RLS
-- =========================================================
-- Dados demonstrativos foram movidos para supabase/dados_teste.sql.
-- As politicas seguras e relacionamentos foram movidos para
-- supabase/correcoes.sql. Nao desative RLS nas tabelas publicas.
