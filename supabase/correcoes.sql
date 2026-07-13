-- ============================================================
-- InSight - Correcoes nao destrutivas para Supabase
-- Execute primeiro supabase/verificacao.sql.
-- Este script nao usa DROP TABLE e nao apaga registros.
-- Politicas RLS existentes das quatro tabelas sao substituidas
-- dentro da mesma transacao para remover permissoes excessivas.
-- ============================================================

begin;

-- 1. Extensao usada para gerar UUIDs nas tabelas de dominio.
create extension if not exists pgcrypto;

-- 2. Tabela de empresas conforme as consultas do backend.
create table if not exists public.empresas (
  id uuid primary key default gen_random_uuid(),
  nome text not null,
  cnpj text not null,
  token_cadastro text not null,
  status text not null default 'ativa',
  criado_em timestamptz not null default now()
);

alter table public.empresas add column if not exists nome text;
alter table public.empresas add column if not exists cnpj text;
alter table public.empresas add column if not exists token_cadastro text;
alter table public.empresas add column if not exists status text default 'ativa';
alter table public.empresas add column if not exists criado_em timestamptz default now();

-- Obrigatoriedade e checks so sao aplicados quando os dados atuais sao compativeis.
do $$
begin
  if not exists (
    select 1 from public.empresas
    where nome is null or btrim(nome) = ''
       or cnpj is null or cnpj !~ '^[0-9]{14}$'
       or token_cadastro is null or btrim(token_cadastro) = ''
       or status is null or lower(btrim(status)) not in ('ativa', 'inativa')
       or criado_em is null
  ) then
    alter table public.empresas
      alter column nome set not null,
      alter column cnpj set not null,
      alter column token_cadastro set not null,
      alter column status set not null,
      alter column criado_em set not null;
  else
    raise notice 'empresas: NOT NULL nao aplicado porque existem dados incompletos ou invalidos.';
  end if;

  if not exists (
    select 1 from pg_constraint
    where conrelid = 'public.empresas'::regclass
      and conname = 'empresas_cnpj_formato'
  ) and not exists (
    select 1 from public.empresas
    where cnpj is null or cnpj !~ '^[0-9]{14}$'
  ) then
    alter table public.empresas
      add constraint empresas_cnpj_formato
      check (cnpj ~ '^[0-9]{14}$');
  end if;

  if not exists (
    select 1 from pg_constraint
    where conrelid = 'public.empresas'::regclass
      and conname = 'empresas_status_valido'
  ) and not exists (
    select 1 from public.empresas
    where status is null or lower(btrim(status)) not in ('ativa', 'inativa')
  ) then
    alter table public.empresas
      add constraint empresas_status_valido
      check (lower(btrim(status)) in ('ativa', 'inativa'));
  end if;
end $$;

do $$
begin
  if not exists (
    select 1
    from public.empresas
    where cnpj is not null
    group by cnpj
    having count(*) > 1
  ) then
    create unique index if not exists uq_empresas_cnpj
      on public.empresas (cnpj)
      where cnpj is not null;
  else
    raise notice 'uq_empresas_cnpj nao criado porque existem CNPJs duplicados.';
  end if;
end $$;

-- 3. Funcionarios: o id deve ser exatamente o UUID de auth.users.
create table if not exists public.funcionarios (
  id uuid primary key references auth.users(id) on delete cascade,
  empresa_id uuid not null references public.empresas(id),
  nome text not null,
  email text not null,
  cargo text not null default 'Funcionario',
  criado_em timestamptz not null default now()
);

alter table public.funcionarios add column if not exists empresa_id uuid;
alter table public.funcionarios add column if not exists nome text;
alter table public.funcionarios add column if not exists email text;
alter table public.funcionarios add column if not exists cargo text default 'Funcionario';
alter table public.funcionarios add column if not exists criado_em timestamptz default now();

-- Remove o gerador aleatorio do id: novos funcionarios devem usar auth.users.id.
alter table public.funcionarios alter column id drop default;

do $$
begin
  if not exists (
    select 1 from public.funcionarios
    where empresa_id is null
       or nome is null or btrim(nome) = ''
       or email is null or btrim(email) = ''
       or criado_em is null
  ) then
    alter table public.funcionarios
      alter column empresa_id set not null,
      alter column nome set not null,
      alter column email set not null,
      alter column cargo set not null,
      alter column criado_em set not null;
  else
    raise notice 'funcionarios: NOT NULL nao aplicado porque existem dados incompletos.';
  end if;

  if not exists (
    select 1 from pg_constraint
    where conrelid = 'public.funcionarios'::regclass
      and contype = 'f'
      and pg_get_constraintdef(oid) ilike
        'FOREIGN KEY (id) REFERENCES auth.users(id)%'
  ) then
    alter table public.funcionarios
      add constraint funcionarios_auth_user_fk
      foreign key (id) references auth.users(id) on delete cascade not valid;
  end if;

  if not exists (
    select 1 from pg_constraint
    where conrelid = 'public.funcionarios'::regclass
      and contype = 'f'
      and pg_get_constraintdef(oid) ilike
        'FOREIGN KEY (empresa_id) REFERENCES empresas(id)%'
  ) then
    alter table public.funcionarios
      add constraint funcionarios_empresa_fk
      foreign key (empresa_id) references public.empresas(id) not valid;
  end if;

  if exists (
    select 1 from pg_constraint
    where conrelid = 'public.funcionarios'::regclass
      and conname = 'funcionarios_auth_user_fk'
      and not convalidated
  ) then
    if not exists (
      select 1 from public.funcionarios f
      where not exists (select 1 from auth.users u where u.id = f.id)
    ) then
      alter table public.funcionarios
        validate constraint funcionarios_auth_user_fk;
    else
      raise notice 'funcionarios_auth_user_fk mantida como NOT VALID: existem funcionarios sem auth.users.';
    end if;
  end if;

  if exists (
    select 1 from pg_constraint
    where conrelid = 'public.funcionarios'::regclass
      and conname = 'funcionarios_empresa_fk'
      and not convalidated
  ) then
    if not exists (
      select 1 from public.funcionarios f
      where f.empresa_id is null
         or not exists (select 1 from public.empresas e where e.id = f.empresa_id)
    ) then
      alter table public.funcionarios
        validate constraint funcionarios_empresa_fk;
    else
      raise notice 'funcionarios_empresa_fk mantida como NOT VALID: existem empresas ausentes ou empresa_id nulo.';
    end if;
  end if;
end $$;

create index if not exists idx_funcionarios_empresa
  on public.funcionarios (empresa_id);

do $$
begin
  if not exists (
    select 1
    from public.funcionarios
    where email is not null
    group by lower(btrim(email))
    having count(*) > 1
  ) then
    create unique index if not exists uq_funcionarios_email_normalizado
      on public.funcionarios (lower(btrim(email)))
      where email is not null;
  else
    raise notice 'Indice de e-mail nao criado porque existem e-mails duplicados.';
  end if;
end $$;

-- 4. Feedbacks sempre pertencem a uma empresa.
create table if not exists public.feedbacks (
  id uuid primary key default gen_random_uuid(),
  empresa_id uuid not null references public.empresas(id),
  cliente text,
  telefone text,
  mensagem text not null,
  tipo text not null default 'texto',
  sentimento text not null default 'neutro',
  origem text not null default 'whatsapp',
  data timestamptz not null default now()
);

alter table public.feedbacks add column if not exists empresa_id uuid;
alter table public.feedbacks add column if not exists cliente text;
alter table public.feedbacks add column if not exists telefone text;
alter table public.feedbacks add column if not exists mensagem text;
alter table public.feedbacks add column if not exists tipo text default 'texto';
alter table public.feedbacks add column if not exists sentimento text default 'neutro';
alter table public.feedbacks add column if not exists origem text default 'whatsapp';
alter table public.feedbacks add column if not exists data timestamptz default now();

do $$
begin
  if not exists (
    select 1 from public.feedbacks
    where empresa_id is null
       or mensagem is null or btrim(mensagem) = ''
       or tipo is null or sentimento is null or origem is null or data is null
  ) then
    alter table public.feedbacks
      alter column empresa_id set not null,
      alter column mensagem set not null,
      alter column tipo set not null,
      alter column sentimento set not null,
      alter column origem set not null,
      alter column data set not null;
  else
    raise notice 'feedbacks: NOT NULL nao aplicado porque existem dados incompletos.';
  end if;

  if not exists (
    select 1 from pg_constraint
    where conrelid = 'public.feedbacks'::regclass
      and contype = 'f'
      and pg_get_constraintdef(oid) ilike
        'FOREIGN KEY (empresa_id) REFERENCES empresas(id)%'
  ) then
    alter table public.feedbacks
      add constraint feedbacks_empresa_fk
      foreign key (empresa_id) references public.empresas(id) not valid;
  end if;

  if exists (
    select 1 from pg_constraint
    where conrelid = 'public.feedbacks'::regclass
      and conname = 'feedbacks_empresa_fk'
      and not convalidated
  ) then
    if not exists (
      select 1 from public.feedbacks fb
      where fb.empresa_id is null
         or not exists (select 1 from public.empresas e where e.id = fb.empresa_id)
    ) then
      alter table public.feedbacks validate constraint feedbacks_empresa_fk;
    else
      raise notice 'feedbacks_empresa_fk mantida como NOT VALID: existem feedbacks sem empresa valida.';
    end if;
  end if;

  if not exists (
    select 1 from pg_constraint
    where conrelid = 'public.feedbacks'::regclass
      and conname = 'feedbacks_mensagem_not_empty'
  ) and not exists (
    select 1 from public.feedbacks
    where mensagem is null or btrim(mensagem) = ''
  ) then
    alter table public.feedbacks
      add constraint feedbacks_mensagem_not_empty
      check (mensagem is not null and btrim(mensagem) <> '');
  end if;

  if not exists (
    select 1 from pg_constraint
    where conrelid = 'public.feedbacks'::regclass
      and conname = 'feedbacks_sentimento_valido'
  ) and not exists (
    select 1 from public.feedbacks
    where sentimento is null
       or lower(btrim(sentimento)) not in ('positivo', 'negativo', 'neutro')
  ) then
    alter table public.feedbacks
      add constraint feedbacks_sentimento_valido
      check (lower(btrim(sentimento)) in ('positivo', 'negativo', 'neutro'));
  end if;
end $$;

create index if not exists idx_feedbacks_empresa_data
  on public.feedbacks (empresa_id, data desc);
create index if not exists idx_feedbacks_data
  on public.feedbacks (data desc);
create index if not exists idx_feedbacks_sentimento
  on public.feedbacks (sentimento);
create index if not exists idx_feedbacks_origem
  on public.feedbacks (origem);

-- 5. Codigos temporarios do fluxo personalizado de confirmacao.
create table if not exists public.cadastro_email_codigos (
  id uuid primary key default gen_random_uuid(),
  email text not null,
  codigo_hash text not null,
  criado_em timestamptz not null default now(),
  expira_em timestamptz not null,
  usado boolean not null default false
);

alter table public.cadastro_email_codigos add column if not exists email text;
alter table public.cadastro_email_codigos add column if not exists codigo_hash text;
alter table public.cadastro_email_codigos add column if not exists criado_em timestamptz default now();
alter table public.cadastro_email_codigos add column if not exists expira_em timestamptz;
alter table public.cadastro_email_codigos add column if not exists usado boolean default false;

do $$
begin
  if not exists (
    select 1 from public.cadastro_email_codigos
    where email is null or btrim(email) = ''
       or codigo_hash is null or btrim(codigo_hash) = ''
       or criado_em is null or expira_em is null or usado is null
  ) then
    alter table public.cadastro_email_codigos
      alter column email set not null,
      alter column codigo_hash set not null,
      alter column criado_em set not null,
      alter column expira_em set not null,
      alter column usado set not null;
  else
    raise notice 'cadastro_email_codigos: NOT NULL nao aplicado por dados incompletos.';
  end if;
end $$;

create index if not exists idx_cadastro_email_codigos_email_criado
  on public.cadastro_email_codigos (lower(btrim(email)), criado_em desc);
create index if not exists idx_cadastro_email_codigos_pendentes
  on public.cadastro_email_codigos (lower(btrim(email)), usado, expira_em);

-- 6. RLS habilitado em todas as tabelas expostas no schema public.
alter table public.empresas enable row level security;
alter table public.funcionarios enable row level security;
alter table public.feedbacks enable row level security;
alter table public.cadastro_email_codigos enable row level security;

-- 7. Remove politicas antigas destas tabelas.
-- Isto nao remove dados; evita que uma politica antiga permissiva continue valendo.
do $$
declare
  politica record;
begin
  for politica in
    select schemaname, tablename, policyname
    from pg_policies
    where schemaname = 'public'
      and tablename in (
        'empresas',
        'funcionarios',
        'feedbacks',
        'cadastro_email_codigos'
      )
  loop
    execute format(
      'drop policy if exists %I on %I.%I',
      politica.policyname,
      politica.schemaname,
      politica.tablename
    );
  end loop;
end $$;

-- 8. Politicas de leitura por auth.uid().
-- O funcionario ve somente o proprio cadastro.
create policy funcionarios_select_proprio
on public.funcionarios
for select
to authenticated
using (
  (select auth.uid()) is not null
  and id = (select auth.uid())
);

-- O funcionario ve somente a empresa vinculada ao proprio auth.users.id.
create policy empresas_select_empresa_do_usuario
on public.empresas
for select
to authenticated
using (
  (select auth.uid()) is not null
  and exists (
    select 1
    from public.funcionarios f
    where f.id = (select auth.uid())
      and f.empresa_id = empresas.id
  )
);

-- O funcionario ve somente feedbacks da empresa vinculada ao seu cadastro.
create policy feedbacks_select_empresa_do_usuario
on public.feedbacks
for select
to authenticated
using (
  (select auth.uid()) is not null
  and exists (
    select 1
    from public.funcionarios f
    where f.id = (select auth.uid())
      and f.empresa_id = feedbacks.empresa_id
  )
);

-- Nao existe politica para cadastro_email_codigos.
-- Portanto anon/authenticated nao conseguem ler ou alterar codigos.

-- 9. Privilegios minimos.
revoke all on table public.empresas from anon, authenticated;
revoke all on table public.funcionarios from anon, authenticated;
revoke all on table public.feedbacks from anon, authenticated;
revoke all on table public.cadastro_email_codigos from anon, authenticated;

-- A coluna token_cadastro nao e exposta nem mesmo para usuarios autenticados.
grant select (id, nome, cnpj, status, criado_em)
  on public.empresas to authenticated;
grant select (id, empresa_id, nome, email, cargo, criado_em)
  on public.funcionarios to authenticated;
grant select (id, empresa_id, cliente, telefone, mensagem, tipo, sentimento, origem, data)
  on public.feedbacks to authenticated;

-- O backend usa exclusivamente a Service Role para operacoes administrativas.
grant usage on schema public to service_role;
grant select, insert, update, delete
  on public.empresas, public.funcionarios, public.feedbacks,
     public.cadastro_email_codigos
  to service_role;

commit;
