-- IA sem custo: as etapas passam a usar o Gemini no plano grátis do Google AI Studio.
-- Cada etapa tem um modelo principal e um reserva: no plano grátis os modelos ficam sobrecarregados
-- ou sem cota com frequência, e a cota diária é contada por modelo. Se o principal falhar, a função
-- tenta o reserva na mesma chamada.
-- Preço zero: no plano grátis não há cobrança. Para garantir, o projeto do Google não deve ter
-- faturamento ativado; sem faturamento, passar da cota só devolve "limite atingido".
-- Os preços do Claude continuam na tabela, caso um dia alguma etapa volte para ele.

update public.config
   set modelos = '{
         "legenda":           {"modelo": "gemini-3.8-flash",      "reserva": "gemini-3.5-flash",      "esforco": "medium"},
         "validador":         {"modelo": "gemini-3.5-flash-lite", "reserva": "gemini-3.6-flash",      "esforco": "medium"},
         "validador_revisao": {"modelo": "gemini-3.8-flash",      "reserva": "gemini-3.5-flash",      "esforco": "medium"},
         "coerencia":         {"modelo": "gemini-3.8-flash",      "reserva": "gemini-3.5-flash-lite", "esforco": "medium"}
       }',
       precos = precos || '{
         "gemini-3.5-flash-lite": {"entrada": 0, "cache_escrita": 0, "cache_leitura": 0, "saida": 0},
         "gemini-3.5-flash":      {"entrada": 0, "cache_escrita": 0, "cache_leitura": 0, "saida": 0},
         "gemini-3.6-flash":      {"entrada": 0, "cache_escrita": 0, "cache_leitura": 0, "saida": 0},
         "gemini-3.8-flash":      {"entrada": 0, "cache_escrita": 0, "cache_leitura": 0, "saida": 0}
       }',
       atualizado_em = now()
 where id = 1;

-- Mesma função da primeira migração, agora devolvendo também o modelo reserva da etapa.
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
  v_modelo_reserva text;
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
  v_modelo_reserva := nullif(cfg.modelos -> p_etapa ->> 'reserva', '');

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
                            'modelo_reserva', v_modelo_reserva,
                            'reserva', round(v_reserva, 6), 'precos', cfg.precos) || v_situacao;
end
$$;

