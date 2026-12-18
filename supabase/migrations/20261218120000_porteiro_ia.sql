-- Porteiro da IA do Quantity Takeoff.
-- Quatro tabelas pequenas e o bucket de atualizações. Nenhum dado de projeto fica aqui.
-- RLS ligado e nenhuma policy: a chave pública (anon/publishable) não lê nem grava nada.
-- Só as Edge Functions e o script admin, com a service_role, chegam às tabelas e às funções.

-- ---- Tabelas ---------------------------------------------------------------------------------

create table public.computadores (
  id          uuid primary key default gen_random_uuid(),
  nome        text not null check (char_length(nome) between 1 and 80),
  rotulo      text,                                   -- Copiado do código de ativação (ex.: nome do colaborador).
  token_hash  text not null unique check (token_hash ~ '^[0-9a-f]{64}$'),
  ativo       boolean not null default true,
  criado_em   timestamptz not null default now(),
  ultimo_uso  timestamptz,
  versao_app  text
);

create table public.codigos_ativacao (
  codigo_hash    text primary key check (codigo_hash ~ '^[0-9a-f]{64}$'),
  rotulo         text not null check (char_length(rotulo) between 1 and 80),
  criado_em      timestamptz not null default now(),
  expira_em      timestamptz not null,
  usado_em       timestamptz,
  computador_id  uuid references public.computadores(id) on delete set null
);

-- Cada chamada à IA reserva antes o pior custo possível e depois grava o custo real.
-- A reserva entra na soma dos limites, então chamadas ao mesmo tempo não passam do limite.
create table public.uso_ia (
  id                    bigint generated always as identity primary key,
  computador_id         uuid not null references public.computadores(id) on delete restrict,
  etapa                 text not null,
  modelo                text,
  situacao              text not null default 'reservado' check (situacao in ('reservado', 'ok', 'erro')),
  tokens_entrada        integer not null default 0,
  tokens_saida          integer not null default 0,
  tokens_cache_escrita  integer not null default 0,
  tokens_cache_leitura  integer not null default 0,
  custo_estimado        numeric(12, 6) not null default 0,   -- US$.
  criado_em             timestamptz not null default now()
);
create index uso_ia_computador_criado on public.uso_ia (computador_id, criado_em);
create index uso_ia_criado on public.uso_ia (criado_em);

-- Uma linha só. Os nomes dos modelos ficam aqui, nunca no código do app.
-- precos: US$ por milhão de tokens. Modelo fora da tabela usa o maior preço dela.
create table public.config (
  id                            smallint primary key default 1 check (id = 1),
  ia_habilitada                 boolean not null default true,
  modelos                       jsonb not null,
  precos                        jsonb not null,
  limite_custo_mensal_total     numeric(10, 2) not null default 20 check (limite_custo_mensal_total >= 0),
  limite_diario_por_computador  numeric(10, 2) not null default 2 check (limite_diario_por_computador >= 0),
  limite_por_minuto             integer not null default 30 check (limite_por_minuto >= 0),
  atualizado_em                 timestamptz not null default now()
);

insert into public.config (id, modelos, precos) values (1,
  '{
     "legenda":           {"modelo": "claude-sonnet-5-5", "esforco": "medium"},
     "validador":         {"modelo": "claude-haiku-5-5",  "esforco": "medium"},
     "validador_revisao": {"modelo": "claude-sonnet-5-5", "esforco": "medium"},
     "coerencia":         {"modelo": "claude-opus-5-5",   "esforco": "medium"}
   }',
  '{
     "claude-haiku-5-5":  {"entrada": 0.10, "cache_escrita": 0.125, "cache_leitura": 0.01, "saida": 0.50},
     "claude-sonnet-5-5": {"entrada": 2.00, "cache_escrita": 2.50,  "cache_leitura": 0.10, "saida": 10.00},
     "claude-sonnet-5":   {"entrada": 2.00, "cache_escrita": 2.50,  "cache_leitura": 0.20, "saida": 10.00},
     "claude-opus-5-5":   {"entrada": 4.00, "cache_escrita": 5.00,  "cache_leitura": 0.20, "saida": 20.00},
     "claude-opus-4-8":   {"entrada": 5.00, "cache_escrita": 6.25,  "cache_leitura": 0.50, "saida": 25.00}
   }');

-- ---- Acesso: só a service_role ---------------------------------------------------------------

alter table public.computadores     enable row level security;
alter table public.codigos_ativacao enable row level security;
alter table public.uso_ia           enable row level security;
alter table public.config           enable row level security;

revoke all on table public.computadores, public.codigos_ativacao, public.uso_ia, public.config
  from public, anon, authenticated;
grant select, insert, update, delete
  on table public.computadores, public.codigos_ativacao, public.uso_ia, public.config
  to service_role;
grant usage, select on sequence public.uso_ia_id_seq to service_role;

-- ---- Funções chamadas pelas Edge Functions e pelo admin --------------------------------------

-- Início do dia e do mês no horário de Brasília: é por eles que os limites zeram.
create or replace function public.qto_inicio(p_unidade text)
returns timestamptz
language sql stable
set search_path = public, pg_temp
as $$
  select date_trunc(p_unidade, now() at time zone 'America/Sao_Paulo') at time zone 'America/Sao_Paulo'
$$;

-- Usa o código (uma vez só, dentro da validade) e cria o computador com o hash do token.
-- O código errado, vencido ou já usado dá a mesma resposta, para não dar pista.
create or replace function public.ativar_computador(
  p_codigo_hash text, p_nome text, p_token_hash text, p_versao text)
returns jsonb
language plpgsql
set search_path = public, pg_temp
as $$
declare
  v_rotulo text;
  v_id uuid;
begin
  update codigos_ativacao set usado_em = now()
   where codigo_hash = p_codigo_hash and usado_em is null and expira_em > now()
  returning rotulo into v_rotulo;
  if not found then
    return jsonb_build_object('ok', false, 'erro', 'codigo_invalido');
  end if;
  insert into computadores (nome, rotulo, token_hash, versao_app, ultimo_uso)
  values (p_nome, v_rotulo, p_token_hash, nullif(p_versao, ''), now())
  returning id into v_id;
  update codigos_ativacao set computador_id = v_id where codigo_hash = p_codigo_hash;
  return jsonb_build_object('ok', true, 'computador_id', v_id, 'nome', p_nome, 'rotulo', v_rotulo);
end
$$;

-- Confere o computador e os limites. Com p_tokens_entrada nulo, só devolve a situação
-- (tela de Configurações). Com ele, reserva o pior custo da chamada e devolve o id da reserva.
create or replace function public.ia_autorizar(
  p_token_hash text, p_versao text, p_etapa text,
  p_tokens_entrada integer default null, p_max_saida integer default null)
returns jsonb
language plpgsql
set search_path = public, pg_temp
as $$
declare
  c computadores;
  cfg config;
  v_dia timestamptz := qto_inicio('day');
  v_mes timestamptz := qto_inicio('month');
  v_modelo text;
  v_esforco text;
  v_preco jsonb;
  v_reserva numeric;
  v_gasto_dia numeric;
  v_gasto_mes_pc numeric;
  v_gasto_mes numeric;
  v_minuto integer;
  v_uso bigint;
  v_situacao jsonb;
begin
  select * into c from computadores where token_hash = p_token_hash;
  if not found then
    return jsonb_build_object('ok', false, 'erro', 'nao_ativado');
  end if;
  if not c.ativo then
    return jsonb_build_object('ok', false, 'erro', 'desativado');
  end if;
  update computadores set ultimo_uso = now(), versao_app = coalesce(nullif(p_versao, ''), versao_app)
   where id = c.id;

  select * into cfg from config where id = 1;

  -- Uma conferência por vez em todo o projeto: o limite mensal é de todos os computadores.
  perform pg_advisory_xact_lock(hashtext('qto_uso_ia'));

  select coalesce(sum(custo_estimado), 0) into v_gasto_mes from uso_ia where criado_em >= v_mes;
  select coalesce(sum(custo_estimado) filter (where criado_em >= v_dia), 0),
         coalesce(sum(custo_estimado), 0),
         count(*) filter (where criado_em >= now() - interval '1 minute')
    into v_gasto_dia, v_gasto_mes_pc, v_minuto
    from uso_ia where computador_id = c.id and criado_em >= least(v_mes, now() - interval '1 minute');

  v_situacao := jsonb_build_object(
    'computador', jsonb_build_object('id', c.id, 'nome', c.nome, 'rotulo', c.rotulo),
    'ia_habilitada', cfg.ia_habilitada,
    'gasto_dia', round(v_gasto_dia, 4), 'limite_dia', cfg.limite_diario_por_computador,
    'gasto_mes_computador', round(v_gasto_mes_pc, 4),
    'gasto_mes_total', round(v_gasto_mes, 4), 'limite_mes_total', cfg.limite_custo_mensal_total);

  if p_tokens_entrada is null then
    return jsonb_build_object('ok', true) || v_situacao;
  end if;

  if not cfg.ia_habilitada then
    return jsonb_build_object('ok', false, 'erro', 'ia_desligada') || v_situacao;
  end if;
  if not (cfg.modelos ? p_etapa) then
    return jsonb_build_object('ok', false, 'erro', 'etapa_desconhecida') || v_situacao;
  end if;
  v_modelo := cfg.modelos -> p_etapa ->> 'modelo';
  v_esforco := coalesce(cfg.modelos -> p_etapa ->> 'esforco', 'medium');

  -- Pior caso: toda a entrada gravada no cache e toda a saída usada.
  v_preco := cfg.precos -> v_modelo;
  if v_preco is null then
    select jsonb_build_object('entrada', max((v ->> 'entrada')::numeric),
                              'cache_escrita', max((v ->> 'cache_escrita')::numeric),
                              'saida', max((v ->> 'saida')::numeric))
      into v_preco from jsonb_each(cfg.precos) as t(k, v);
  end if;
  v_reserva := (greatest(p_tokens_entrada, 0)
                * greatest((v_preco ->> 'entrada')::numeric, (v_preco ->> 'cache_escrita')::numeric)
                + greatest(p_max_saida, 0) * (v_preco ->> 'saida')::numeric) / 1e6;

  if v_minuto >= cfg.limite_por_minuto then
    return jsonb_build_object('ok', false, 'erro', 'muitas_chamadas') || v_situacao;
  end if;
  if v_gasto_dia + v_reserva > cfg.limite_diario_por_computador then
    return jsonb_build_object('ok', false, 'erro', 'limite_diario') || v_situacao;
  end if;
  if v_gasto_mes + v_reserva > cfg.limite_custo_mensal_total then
    return jsonb_build_object('ok', false, 'erro', 'limite_mensal') || v_situacao;
  end if;

  insert into uso_ia (computador_id, etapa, modelo, custo_estimado)
  values (c.id, p_etapa, v_modelo, v_reserva)
  returning id into v_uso;

  return jsonb_build_object('ok', true, 'uso_id', v_uso, 'modelo', v_modelo, 'esforco', v_esforco,
                            'reserva', round(v_reserva, 6), 'precos', cfg.precos) || v_situacao;
end
$$;

-- Troca a reserva pelo consumo real informado pela API.
create or replace function public.ia_registrar(
  p_uso_id bigint, p_situacao text, p_modelo text,
  p_tokens_entrada integer, p_tokens_saida integer,
  p_tokens_cache_escrita integer, p_tokens_cache_leitura integer, p_custo numeric)
returns void
language sql
set search_path = public, pg_temp
as $$
  update uso_ia
     set situacao = p_situacao, modelo = coalesce(p_modelo, modelo),
         tokens_entrada = coalesce(p_tokens_entrada, 0), tokens_saida = coalesce(p_tokens_saida, 0),
         tokens_cache_escrita = coalesce(p_tokens_cache_escrita, 0),
         tokens_cache_leitura = coalesce(p_tokens_cache_leitura, 0),
         custo_estimado = coalesce(p_custo, custo_estimado)
   where id = p_uso_id and situacao = 'reservado'
$$;

-- Resumo do mês para o script admin: por computador e por modelo.
create or replace function public.uso_do_mes(p_mes date default null)
returns jsonb
language sql stable
set search_path = public, pg_temp
as $$
  with periodo as (
    select coalesce(date_trunc('month', p_mes::timestamp), date_trunc('month', now() at time zone 'America/Sao_Paulo'))
             at time zone 'America/Sao_Paulo' as inicio
  ), linhas as (
    select u.*, c.nome, c.rotulo
      from uso_ia u join computadores c on c.id = u.computador_id, periodo p
     where u.criado_em >= p.inicio and u.criado_em < p.inicio + interval '1 month'
  )
  select jsonb_build_object(
    'inicio', (select inicio from periodo),
    'total', coalesce((select round(sum(custo_estimado), 4) from linhas), 0),
    'chamadas', (select count(*) from linhas),
    'reservas_abertas', (select count(*) from linhas where situacao = 'reservado'),
    'por_computador', coalesce((
      select jsonb_agg(jsonb_build_object('nome', nome, 'rotulo', rotulo, 'chamadas', n, 'custo', custo) order by custo desc)
        from (select nome, rotulo, count(*) n, round(sum(custo_estimado), 4) custo from linhas group by computador_id, nome, rotulo) x), '[]'),
    'por_modelo', coalesce((
      select jsonb_agg(jsonb_build_object('modelo', modelo, 'chamadas', n, 'entrada', e, 'saida', s,
                                          'cache_escrita', ce, 'cache_leitura', cl, 'custo', custo) order by custo desc)
        from (select modelo, count(*) n, sum(tokens_entrada) e, sum(tokens_saida) s, sum(tokens_cache_escrita) ce,
                     sum(tokens_cache_leitura) cl, round(sum(custo_estimado), 4) custo
                from linhas group by modelo) y), '[]'))
$$;

revoke all on function public.qto_inicio(text) from public, anon, authenticated;
revoke all on function public.ativar_computador(text, text, text, text) from public, anon, authenticated;
revoke all on function public.ia_autorizar(text, text, text, integer, integer) from public, anon, authenticated;
revoke all on function public.ia_registrar(bigint, text, text, integer, integer, integer, integer, numeric) from public, anon, authenticated;
revoke all on function public.uso_do_mes(date) from public, anon, authenticated;
grant execute on function public.qto_inicio(text) to service_role;
grant execute on function public.ativar_computador(text, text, text, text) to service_role;
grant execute on function public.ia_autorizar(text, text, text, integer, integer) to service_role;
grant execute on function public.ia_registrar(bigint, text, text, integer, integer, integer, integer, numeric) to service_role;
grant execute on function public.uso_do_mes(date) to service_role;

-- ---- Atualizações: bucket público, só leitura para todos -------------------------------------
-- Sem policy de escrita: só a service_role ou uma chave S3 do Storage enviam arquivos.

insert into storage.buckets (id, name, public)
values ('atualizacoes', 'atualizacoes', true)
on conflict (id) do nothing;
