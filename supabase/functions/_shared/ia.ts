// Função `ia`: o porteiro entre o app e o Claude.
// 1. confere o token do computador; 2. confere os limites e reserva o pior custo;
// 3. monta a pergunta aqui no servidor (o app manda só dados, nunca o prompt);
// 4. chama o Claude; 5. confere o JSON; 6. troca a reserva pelo custo real.

import type { Banco } from './banco.ts';
import {
  custo, erro, ETAPAS_VALIDADOR, type Json, LIMITES, lerCorpo, lerPareceres, lerPedidoValidador, maxSaida, montarValidador,
  resposta, sha256, tokenDoPedido, versaoDoApp,
} from './porteiro.ts';

export type Dependencias = {
  banco: Banco;
  claude: (params: Json) => Promise<Json>;
  temChave: boolean;
};

const RECUSAS: Record<string, [number, string]> = {
  nao_ativado: [401, 'Este computador não está ativado. Ative com o código recebido do administrador.'],
  desativado: [403, 'Este computador foi desativado pelo administrador. O programa continua funcionando sem IA.'],
  ia_desligada: [503, 'A IA está desligada pelo administrador. O programa continua funcionando sem IA.'],
  etapa_desconhecida: [400, 'Etapa sem modelo configurado.'],
  muitas_chamadas: [429, 'Muitas chamadas em um minuto. Aguarde um pouco e tente de novo.'],
  limite_diario: [429, 'Este computador atingiu o limite diário de uso da IA. Volta amanhã.'],
  limite_mensal: [429, 'O limite mensal de uso da IA foi atingido. Fale com o administrador.'],
};

const ETAPAS_FUTURAS = ['legenda', 'coerencia'];

function situacao(r: Json): Json {
  const { computador, ia_habilitada, gasto_dia, limite_dia, gasto_mes_computador, gasto_mes_total, limite_mes_total } = r;
  return { computador, ia_habilitada, gasto_dia, limite_dia, gasto_mes_computador, gasto_mes_total, limite_mes_total };
}

function recusa(r: Json | null): Response {
  const codigo = String(r?.erro ?? 'indisponivel');
  const [status, mensagem] = RECUSAS[codigo] ?? [503, 'O serviço de IA está fora do ar. Tente de novo em alguns minutos.'];
  return erro(status, codigo, mensagem, r && 'computador' in r ? { situacao: situacao(r) } : {});
}

export async function tratarIA(req: Request, deps: Dependencias): Promise<Response> {
  if (req.method !== 'POST') return erro(405, 'metodo', 'Use POST.');
  const token = tokenDoPedido(req);
  if (!token) return recusa({ erro: 'nao_ativado' });
  const corpo = await lerCorpo(req, LIMITES.corpoBytes);
  if (corpo === 'grande') return erro(413, 'pedido_grande', `O pedido passa de ${LIMITES.corpoBytes / 1024 / 1024} MB. Mande lotes menores.`);
  if (corpo === null) return erro(400, 'pedido_invalido', 'Envie um JSON.');

  const etapa = String(corpo.etapa ?? '');
  const base = { p_token_hash: await sha256(token), p_versao: versaoDoApp(corpo.versao_app), p_etapa: etapa };
  const autorizar = async (extra: Json = {}) => {
    try {
      return await deps.banco.rpc('ia_autorizar', { ...base, ...extra });
    } catch {
      return null;
    }
  };

  if (etapa === 'status') {
    const r = await autorizar();
    return r?.ok ? resposta(200, { ok: true, situacao: situacao(r) }) : recusa(r);
  }
  if (ETAPAS_FUTURAS.includes(etapa)) return erro(501, 'etapa_futura', `A etapa "${etapa}" ainda não está disponível neste servidor.`);
  if (!ETAPAS_VALIDADOR.includes(etapa)) return erro(400, 'pedido_invalido', 'Etapa desconhecida.');

  const pedido = lerPedidoValidador(corpo);
  if (typeof pedido === 'string') return erro(400, 'pedido_invalido', pedido);

  if (!deps.temChave) {
    const r = await autorizar(); // Confere o computador antes, para não contar nada a quem não é ativado.
    return r?.ok ? erro(503, 'sem_chave', 'A IA ainda não foi configurada no servidor.') : recusa(r);
  }

  const { tokens } = montarValidador(pedido, '', 'medium');
  const r = await autorizar({ p_tokens_entrada: tokens, p_max_saida: maxSaida(pedido.candidatos.length) });
  if (!r?.ok) return recusa(r);
  const usoId = r.uso_id, modelo = String(r.modelo), precos = (r.precos ?? {}) as Record<string, never>;
  const { params } = montarValidador(pedido, modelo, String(r.esforco || 'medium'));

  const registrar = (args: Json) => deps.banco.rpc('ia_registrar', { p_uso_id: usoId, p_modelo: null, p_tokens_entrada: 0, p_tokens_saida: 0, p_tokens_cache_escrita: 0, p_tokens_cache_leitura: 0, ...args }).catch(() => null);

  let mensagem: Json;
  try {
    mensagem = await deps.claude(params);
  } catch (e) {
    // Erro com código HTTP não é cobrado pela API: a reserva zera. Sem código (conexão caiu,
    // tempo esgotado), não dá para saber se houve cobrança: a reserva fica como custo.
    const status = Number((e as { status?: unknown })?.status);
    await registrar({ p_situacao: 'erro', p_custo: Number.isFinite(status) && status > 0 ? 0 : null });
    const [codigo, mensagemErro] = status === 429 ? ['servico_ocupado', 'O serviço de IA está ocupado. Tente de novo em alguns minutos.']
      : ['falha_servico', 'O serviço de IA não respondeu. Os candidatos ficam pendentes, aguardando validação.'];
    return erro(502, codigo, mensagemErro);
  }

  const gasto = custo(mensagem, modelo, precos);
  await registrar({
    p_situacao: 'ok', p_modelo: gasto.modelo, p_tokens_entrada: gasto.uso.entrada, p_tokens_saida: gasto.uso.saida,
    p_tokens_cache_escrita: gasto.uso.cache_escrita, p_tokens_cache_leitura: gasto.uso.cache_leitura, p_custo: gasto.usd,
  });
  const { pareceres, aviso } = lerPareceres(mensagem, pedido.candidatos.length, pedido.equipamentos);
  const s = situacao(r); // Lida antes desta chamada: soma o custo dela.
  const mais = (k: string) => Math.round((Number(s[k]) + gasto.usd) * 1e4) / 1e4;
  return resposta(200, {
    ok: true, etapa, pareceres, aviso,
    uso: { modelo: gasto.modelo, ...gasto.uso, custo_usd: gasto.usd },
    situacao: { ...s, gasto_dia: mais('gasto_dia'), gasto_mes_computador: mais('gasto_mes_computador'), gasto_mes_total: mais('gasto_mes_total') },
  });
}
