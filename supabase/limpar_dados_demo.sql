-- Limpeza opcional e deliberadamente limitada aos dados marcados com [DEMO].
-- Execute somente no ambiente separado de demonstracao e apos revisar o CNPJ.

begin;

delete from public.feedbacks
where empresa_id in (
  select id from public.empresas where cnpj = '99999999000199'
)
and mensagem like '[DEMO]%';

-- A empresa nao e removida automaticamente porque pode estar vinculada
-- a um usuario demonstrativo em public.funcionarios/auth.users.

commit;
