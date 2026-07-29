-- ============================================================
-- InSight - Seed opcional de demonstracao
-- Execute somente em um projeto Supabase separado para demo.
-- Nao cria usuarios em auth.users e nao habilita cadastro publico.
-- Execute antes: correcoes.sql, adicionar_campos_ia_feedbacks.sql
-- e whatsapp_ia_programacao.sql.
-- ============================================================

begin;

insert into public.empresas (nome, cnpj, token_cadastro, status)
select
  '[DEMO] Empresa InSight',
  '99999999000199',
  null,
  'ativa'
where not exists (
  select 1
  from public.empresas
  where cnpj = '99999999000199'
);

with empresa_demo as (
  select id
  from public.empresas
  where cnpj = '99999999000199'
  limit 1
),
dados (
  cliente,
  telefone,
  mensagem,
  tipo,
  sentimento,
  categoria,
  urgencia,
  origem,
  local_atendimento,
  tags,
  deslocamento
) as (
  values
    ('[DEMO] Marina Alves', '5500000000001', '[DEMO] Atendimento rapido e muito atencioso.', 'texto', 'positivo', 'atendimento', 'baixa', 'formulario', 'Loja Centro', array['elogio','atendimento'], interval '2 hours'),
    ('[DEMO] Lucas Rocha', '5500000000002', '[DEMO] O produto chegou antes do prazo e em perfeito estado.', 'texto', 'positivo', 'qualidade', 'baixa', 'whatsapp', 'E-commerce', array['entrega','produto'], interval '1 day'),
    ('[DEMO] Camila Nunes', '5500000000003', '[DEMO] Gostaria de confirmar o prazo para retorno da equipe.', 'texto', 'neutro', 'prazo', 'media', 'email', 'Suporte', array['prazo','retorno'], interval '3 days'),
    ('[DEMO] Rafael Lima', '5500000000004', '[DEMO] A navegacao funciona, mas poderia ser mais simples no celular.', 'texto', 'neutro', 'sistema', 'baixa', 'formulario', 'Aplicativo', array['usabilidade','mobile'], interval '6 days'),
    ('[DEMO] Beatriz Costa', '5500000000005', '[DEMO] O atendimento demorou mais do que o esperado.', 'texto', 'negativo', 'atendimento', 'media', 'whatsapp', 'Suporte', array['demora','atendimento'], interval '8 days'),
    ('[DEMO] Joao Martins', '5500000000006', '[DEMO] Recebi uma cobranca diferente do valor informado.', 'texto', 'negativo', 'preco', 'alta', 'email', 'Financeiro', array['cobranca','retorno'], interval '12 days'),
    ('[DEMO] Aline Souza', '5500000000007', '[DEMO] A equipe resolveu meu problema com clareza.', 'texto', 'positivo', 'atendimento', 'baixa', 'whatsapp', 'Suporte', array['resolucao','elogio'], interval '18 days'),
    ('[DEMO] Bruno Dias', '5500000000008', '[DEMO] Preciso de mais informacoes sobre a atualizacao do sistema.', 'texto', 'neutro', 'sistema', 'media', 'formulario', 'Portal', array['duvida','sistema'], interval '24 days'),
    ('[DEMO] Fernanda Melo', '5500000000009', '[DEMO] O pedido atrasou e ainda nao recebi uma previsao.', 'audio', 'negativo', 'prazo', 'alta', 'whatsapp', 'E-commerce', array['atraso','urgente'], interval '35 days'),
    ('[DEMO] Diego Ramos', '5500000000010', '[DEMO] Gostei da qualidade e compraria novamente.', 'texto', 'positivo', 'qualidade', 'baixa', 'formulario', 'Loja Norte', array['qualidade','recompra'], interval '42 days'),
    ('[DEMO] Patricia Reis', '5500000000011', '[DEMO] O preco esta dentro do esperado para o servico.', 'texto', 'neutro', 'preco', 'baixa', 'email', 'Comercial', array['preco','avaliacao'], interval '57 days'),
    ('[DEMO] Gustavo Freitas', '5500000000012', '[DEMO] O aplicativo apresentou erro ao concluir a solicitacao.', 'texto', 'negativo', 'sistema', 'alta', 'formulario', 'Aplicativo', array['erro','sistema'], interval '70 days')
)
insert into public.feedbacks (
  empresa_id,
  cliente,
  telefone,
  mensagem,
  tipo,
  sentimento,
  categoria,
  urgencia,
  origem,
  local_atendimento,
  tags,
  resumo,
  ia_modelo,
  data
)
select
  empresa_demo.id,
  dados.cliente,
  dados.telefone,
  dados.mensagem,
  dados.tipo,
  dados.sentimento,
  dados.categoria,
  dados.urgencia,
  dados.origem,
  dados.local_atendimento,
  dados.tags,
  dados.mensagem,
  'demo-seed',
  now() - dados.deslocamento
from empresa_demo
cross join dados
where not exists (
  select 1
  from public.feedbacks existente
  where existente.empresa_id = empresa_demo.id
    and existente.origem in ('demonstracao', 'formulario', 'whatsapp', 'email')
    and existente.mensagem = dados.mensagem
);

commit;

-- Para acessar a empresa demo, crie manualmente um usuario exclusivo no
-- Supabase Auth e um registro em public.funcionarios com o mesmo UUID.
-- Nao publique senha, token de cadastro ou chave administrativa.
