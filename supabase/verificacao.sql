-- ============================================================
-- InSight - Verificacao segura da estrutura atual do Supabase
-- Este arquivo executa somente consultas SELECT.
-- Nao cria, altera ou apaga tabelas, politicas ou dados.
-- ============================================================

-- 1. Confirma quais tabelas esperadas existem no schema public.
select
  esperado.nome as tabela_esperada,
  case when tabela.table_name is null then 'AUSENTE' else 'OK' end as resultado
from (
  values
    ('empresas'),
    ('funcionarios'),
    ('feedbacks'),
    ('cadastro_email_codigos')
) as esperado(nome)
left join information_schema.tables tabela
  on tabela.table_schema = 'public'
 and tabela.table_name = esperado.nome
order by esperado.nome;

-- 2. Lista colunas, tipos, obrigatoriedade e valores padrao.
select
  table_name,
  ordinal_position,
  column_name,
  data_type,
  udt_name,
  is_nullable,
  column_default
from information_schema.columns
where table_schema = 'public'
  and table_name in (
    'empresas',
    'funcionarios',
    'feedbacks',
    'cadastro_email_codigos'
  )
order by table_name, ordinal_position;

-- 3. Lista chaves primarias, estrangeiras, unicidade e checks.
select
  tc.table_name,
  tc.constraint_name,
  tc.constraint_type,
  pg_get_constraintdef(pc.oid) as definicao
from information_schema.table_constraints tc
join pg_constraint pc
  on pc.conname = tc.constraint_name
join pg_class rel
  on rel.oid = pc.conrelid
join pg_namespace ns
  on ns.oid = rel.relnamespace
where tc.table_schema = 'public'
  and ns.nspname = 'public'
  and tc.table_name in (
    'empresas',
    'funcionarios',
    'feedbacks',
    'cadastro_email_codigos'
  )
order by tc.table_name, tc.constraint_type, tc.constraint_name;

-- 4. Lista indices usados para unicidade, relacionamentos e dashboard.
select
  tablename,
  indexname,
  indexdef
from pg_indexes
where schemaname = 'public'
  and tablename in (
    'empresas',
    'funcionarios',
    'feedbacks',
    'cadastro_email_codigos'
  )
order by tablename, indexname;

-- 5. Confirma se RLS esta habilitado e se esta forcado.
select
  relname as tabela,
  relrowsecurity as rls_habilitado,
  relforcerowsecurity as rls_forcado
from pg_class
where relnamespace = 'public'::regnamespace
  and relname in (
    'empresas',
    'funcionarios',
    'feedbacks',
    'cadastro_email_codigos'
  )
order by relname;

-- 6. Lista todas as politicas RLS atuais para identificar permissoes amplas.
select
  schemaname,
  tablename,
  policyname,
  permissive,
  roles,
  cmd,
  qual,
  with_check
from pg_policies
where schemaname = 'public'
  and tablename in (
    'empresas',
    'funcionarios',
    'feedbacks',
    'cadastro_email_codigos'
  )
order by tablename, policyname;

-- 7. Lista privilegios concedidos a anon, authenticated e service_role.
select
  grantee,
  table_name,
  privilege_type
from information_schema.role_table_grants
where table_schema = 'public'
  and table_name in (
    'empresas',
    'funcionarios',
    'feedbacks',
    'cadastro_email_codigos'
  )
  and grantee in ('anon', 'authenticated', 'service_role')
order by table_name, grantee, privilege_type;

-- 8. Verifica problemas de integridade sem mostrar dados pessoais.
select 'empresas_sem_nome' as verificacao, count(*) as quantidade
from public.empresas
where nome is null or btrim(nome) = ''
union all
select 'empresas_sem_cnpj', count(*)
from public.empresas
where cnpj is null or cnpj !~ '^[0-9]{14}$'
union all
select 'empresas_sem_token', count(*)
from public.empresas
where token_cadastro is null or btrim(token_cadastro) = ''
union all
select 'empresas_status_invalido', count(*)
from public.empresas
where status is null or lower(btrim(status)) not in ('ativa', 'inativa')
union all
select 'funcionarios_sem_empresa', count(*)
from public.funcionarios
where empresa_id is null
union all
select 'funcionarios_empresa_inexistente', count(*)
from public.funcionarios f
where f.empresa_id is not null
  and not exists (
    select 1 from public.empresas e where e.id = f.empresa_id
  )
union all
select 'funcionarios_sem_auth_user', count(*)
from public.funcionarios f
where not exists (
  select 1 from auth.users u where u.id = f.id
)
union all
select 'auth_users_sem_funcionario', count(*)
from auth.users u
where not exists (
  select 1 from public.funcionarios f where f.id = u.id
)
union all
select 'feedbacks_sem_empresa', count(*)
from public.feedbacks
where empresa_id is null
union all
select 'feedbacks_empresa_inexistente', count(*)
from public.feedbacks fb
where fb.empresa_id is not null
  and not exists (
    select 1 from public.empresas e where e.id = fb.empresa_id
  )
union all
select 'feedbacks_sem_mensagem', count(*)
from public.feedbacks
where mensagem is null or btrim(mensagem) = '';

-- 9. Verifica duplicidades que impediriam indices unicos.
select 'cnpj_duplicado' as verificacao, count(*) as grupos_duplicados
from (
  select cnpj
  from public.empresas
  where cnpj is not null
  group by cnpj
  having count(*) > 1
) duplicados
union all
select 'email_funcionario_duplicado', count(*)
from (
  select lower(btrim(email))
  from public.funcionarios
  where email is not null
  group by lower(btrim(email))
  having count(*) > 1
) duplicados;

