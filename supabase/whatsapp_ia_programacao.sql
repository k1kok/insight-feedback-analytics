-- =========================================================
-- InSight - WhatsApp, IA e identificacao de clientes
-- Script seguro para Supabase: nao remove dados existentes.
-- =========================================================

create extension if not exists pgcrypto;

-- =========================================================
-- 1. Clientes identificados pelo WhatsApp
-- =========================================================
create table if not exists public.clientes (
  id uuid primary key default gen_random_uuid(),
  empresa_id uuid not null,
  nome text,
  telefone text not null,
  local_atendimento text,
  criado_em timestamptz default now(),
  atualizado_em timestamptz default now(),
  unique (empresa_id, telefone)
);

alter table public.clientes
  add column if not exists empresa_id uuid;

alter table public.clientes
  add column if not exists nome text;

alter table public.clientes
  add column if not exists telefone text;

alter table public.clientes
  add column if not exists local_atendimento text;

alter table public.clientes
  add column if not exists criado_em timestamptz default now();

alter table public.clientes
  add column if not exists atualizado_em timestamptz default now();

alter table public.clientes
  alter column criado_em set default now();

alter table public.clientes
  alter column atualizado_em set default now();

create unique index if not exists uq_clientes_empresa_telefone
  on public.clientes (empresa_id, telefone);

create index if not exists idx_clientes_empresa_nome
  on public.clientes (empresa_id, nome);

-- =========================================================
-- 2. Sessoes de conversa do WhatsApp
-- =========================================================
create table if not exists public.whatsapp_sessoes (
  id uuid primary key default gen_random_uuid(),
  empresa_id uuid not null,
  telefone text not null,
  etapa text not null,
  dados_temp jsonb default '{}'::jsonb,
  feedback_pendente text,
  atualizado_em timestamptz default now(),
  unique (empresa_id, telefone)
);

alter table public.whatsapp_sessoes
  add column if not exists empresa_id uuid;

alter table public.whatsapp_sessoes
  add column if not exists telefone text;

alter table public.whatsapp_sessoes
  add column if not exists etapa text;

alter table public.whatsapp_sessoes
  add column if not exists dados_temp jsonb default '{}'::jsonb;

alter table public.whatsapp_sessoes
  add column if not exists feedback_pendente text;

alter table public.whatsapp_sessoes
  add column if not exists atualizado_em timestamptz default now();

alter table public.whatsapp_sessoes
  alter column dados_temp set default '{}'::jsonb;

alter table public.whatsapp_sessoes
  alter column atualizado_em set default now();

create unique index if not exists uq_whatsapp_sessoes_empresa_telefone
  on public.whatsapp_sessoes (empresa_id, telefone);

create index if not exists idx_whatsapp_sessoes_etapa
  on public.whatsapp_sessoes (empresa_id, etapa);

-- =========================================================
-- 3. Campos de cliente e IA na tabela oficial de feedbacks
-- =========================================================
alter table public.feedbacks
  add column if not exists cliente_id uuid;

alter table public.feedbacks
  add column if not exists telefone text;

alter table public.feedbacks
  add column if not exists local_atendimento text;

alter table public.feedbacks
  add column if not exists categoria text;

alter table public.feedbacks
  add column if not exists urgencia text;

alter table public.feedbacks
  add column if not exists resumo text;

alter table public.feedbacks
  add column if not exists resposta_sugerida text;

alter table public.feedbacks
  add column if not exists ia_modelo text;

alter table public.feedbacks
  add column if not exists ia_processado_em timestamptz;

alter table public.feedbacks
  add column if not exists ia_erro text;

alter table public.feedbacks
  add column if not exists tags text[] default '{}';

do $$
begin
  if not exists (
    select 1
    from pg_constraint
    where conname = 'feedbacks_cliente_id_fkey'
  ) then
    alter table public.feedbacks
      add constraint feedbacks_cliente_id_fkey
      foreign key (cliente_id)
      references public.clientes(id)
      not valid;
  end if;
end $$;

-- =========================================================
-- 4. Mensagens programadas
-- Recurso secundario para prototipo; manter em mock por padrao.
-- =========================================================
create table if not exists public.mensagens_programadas (
  id uuid primary key default gen_random_uuid(),
  empresa_id uuid not null,
  telefone text not null,
  mensagem text,
  template_nome text,
  template_linguagem text default 'pt_BR',
  template_parametros jsonb,
  tipo text default 'texto',
  status text default 'pendente',
  agendada_para timestamptz not null,
  enviada_em timestamptz,
  erro text,
  tentativas integer default 0,
  criado_em timestamptz default now()
);

alter table public.mensagens_programadas
  add column if not exists empresa_id uuid;

alter table public.mensagens_programadas
  add column if not exists telefone text;

alter table public.mensagens_programadas
  add column if not exists mensagem text;

alter table public.mensagens_programadas
  add column if not exists template_nome text;

alter table public.mensagens_programadas
  add column if not exists template_linguagem text default 'pt_BR';

alter table public.mensagens_programadas
  add column if not exists template_parametros jsonb;

alter table public.mensagens_programadas
  add column if not exists tipo text default 'texto';

alter table public.mensagens_programadas
  add column if not exists status text default 'pendente';

alter table public.mensagens_programadas
  add column if not exists agendada_para timestamptz;

alter table public.mensagens_programadas
  add column if not exists enviada_em timestamptz;

alter table public.mensagens_programadas
  add column if not exists erro text;

alter table public.mensagens_programadas
  add column if not exists tentativas integer default 0;

alter table public.mensagens_programadas
  add column if not exists criado_em timestamptz default now();

alter table public.mensagens_programadas
  alter column template_linguagem set default 'pt_BR';

alter table public.mensagens_programadas
  alter column tipo set default 'texto';

alter table public.mensagens_programadas
  alter column status set default 'pendente';

alter table public.mensagens_programadas
  alter column tentativas set default 0;

alter table public.mensagens_programadas
  alter column criado_em set default now();

-- =========================================================
-- 5. Logs de envios pelo WhatsApp
-- =========================================================
create table if not exists public.whatsapp_envios (
  id uuid primary key default gen_random_uuid(),
  empresa_id uuid,
  telefone text,
  mensagem text,
  tipo text,
  status text,
  modo text,
  resposta_meta jsonb,
  erro text,
  criado_em timestamptz default now()
);

alter table public.whatsapp_envios
  add column if not exists empresa_id uuid;

alter table public.whatsapp_envios
  add column if not exists telefone text;

alter table public.whatsapp_envios
  add column if not exists mensagem text;

alter table public.whatsapp_envios
  add column if not exists tipo text;

alter table public.whatsapp_envios
  add column if not exists status text;

alter table public.whatsapp_envios
  add column if not exists modo text;

alter table public.whatsapp_envios
  add column if not exists resposta_meta jsonb;

alter table public.whatsapp_envios
  add column if not exists erro text;

alter table public.whatsapp_envios
  add column if not exists criado_em timestamptz default now();

alter table public.whatsapp_envios
  alter column criado_em set default now();

-- =========================================================
-- 6. Indices uteis
-- =========================================================
create index if not exists idx_feedbacks_empresa_data
  on public.feedbacks (empresa_id, data desc);

create index if not exists idx_feedbacks_cliente_id
  on public.feedbacks (cliente_id);

create index if not exists idx_feedbacks_sentimento
  on public.feedbacks (sentimento);

create index if not exists idx_feedbacks_categoria
  on public.feedbacks (categoria);

create index if not exists idx_feedbacks_urgencia
  on public.feedbacks (urgencia);

create index if not exists idx_mensagens_programadas_status_agendada
  on public.mensagens_programadas (status, agendada_para);

create index if not exists idx_whatsapp_envios_criado_em
  on public.whatsapp_envios (criado_em desc);

-- =========================================================
-- 7. Protecao das tabelas acessadas exclusivamente pelo backend
-- =========================================================
alter table public.clientes enable row level security;
alter table public.whatsapp_sessoes enable row level security;
alter table public.mensagens_programadas enable row level security;
alter table public.whatsapp_envios enable row level security;

revoke all on table public.clientes from anon, authenticated;
revoke all on table public.whatsapp_sessoes from anon, authenticated;
revoke all on table public.mensagens_programadas from anon, authenticated;
revoke all on table public.whatsapp_envios from anon, authenticated;

grant select, insert, update, delete
  on public.clientes,
     public.whatsapp_sessoes,
     public.mensagens_programadas,
     public.whatsapp_envios
  to service_role;
