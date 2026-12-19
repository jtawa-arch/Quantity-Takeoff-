// Função `ia`: o porteiro entre o app e o modelo de IA.
// 1. confere o token do computador; 2. confere os limites e reserva o pior custo;
// 3. monta a pergunta aqui no servidor (o app manda só dados, nunca o prompt);
// 4. chama o modelo da etapa (Gemini ou Claude, conforme a tabela config); 5. confere o JSON;
// 6. troca a reserva pelo custo real.

import type { Banco } from './banco.ts';
import {
  custo, erro, ETAPAS_VALIDADOR, type Json, LIMITES, lerCorpo, lerItensLegenda, lerPareceres, lerPedidoLegenda, lerPedidoValidador,
  maxSaidaDo, paraClaude, paraGemini, type Pergunta, perguntaLegenda, perguntaValidador, precoDoModelo, provedor, resposta,
  type Resultado, resultadoDoClaude, resultadoDoGemini, sha256, tokenDoPedido, versaoDoApp,
} from './porteiro.ts';

export type Dependencias = {
  banco: Banco;
  // Só existe o fornecedor cuja chave está nos secrets do projeto.
  gemini?: (params: Json, modelo: string, segundos?: number) => Promise<Json>;
  claude?: (params: Json) => Promise<Json>;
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

const ETAPAS_FUTURAS = ['coerencia'];
// Sobrecarga, cota esgotada ou falha passageira do fornecedor: vale tentar o modelo reserva.
const TENTAR_RESERVA = [429, 500, 503, 504];
// O Supabase encerra a função perto de 150 s. O principal tem até 60 s; o reserva, o que sobrar até 135 s.
const PRAZO_PRINCIPAL = 60, PRAZO_TOTAL = 135;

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
  // Cada etapa lê o próprio pedido, monta a própria pergunta e confere a própria resposta.
  let pergunta: Pergunta;
  let ler: (r: Resultado) => Json;
  if (ETAPAS_VALIDADOR.includes(etapa)) {
    const pedido = lerPedidoValidador(corpo);
    if (typeof pedido === 'string') return erro(400, 'pedido_invalido', pedido);
    pergunta = perguntaValidador(pedido);
    ler = (r) => lerPareceres(r, pedido.candidatos.length, pedido.equipamentos);
  } else if (etapa === 'legenda') {
    const pedido = lerPedidoLegenda(corpo);
    if (typeof pedido === 'string') return erro(400, 'pedido_invalido', pedido);
    pergunta = perguntaLegenda(pedido);
    ler = (r) => lerItensLegenda(r, pedido.itens.length, pedido.equipamentos);
  } else {
    return erro(400, 'pedido_invalido', 'Etapa desconhecida.');
  }

  // O teto de saída depende do modelo, que só se sabe na autorização: reserva pelo maior dos dois.
  const teto = Math.max(maxSaidaDo('gemini-', pergunta.candidatos), maxSaidaDo('claude-', pergunta.candidatos));
  const r = await autorizar({ p_tokens_entrada: pergunta.tokens, p_max_saida: teto });
  if (!r?.ok) return recusa(r);
  const usoId = r.uso_id, modelo = String(r.modelo), precos = (r.precos ?? {}) as Record<string, never>;

  const registrar = (args: Json) => deps.banco.rpc('ia_registrar', {
    p_uso_id: usoId, p_modelo: null, p_tokens_entrada: 0, p_tokens_saida: 0, p_tokens_cache_escrita: 0, p_tokens_cache_leitura: 0, ...args,
  }).catch(() => null);

  const inicio = Date.now();
  const chamarCom = (m: string): ((segundos: number) => Promise<Resultado>) | null => {
    const qual = provedor(m);
    if (qual === 'gemini' && deps.gemini) return async (segundos) => resultadoDoGemini(await deps.gemini!(paraGemini(pergunta, m), m, segundos), m);
    if (qual === 'claude' && deps.claude) return async () => resultadoDoClaude(await deps.claude!(paraClaude(pergunta, m, String(r.esforco || 'medium'))), m);
    return null;
  };
  const principal = chamarCom(modelo);
  if (!principal) {
    await registrar({ p_situacao: 'erro', p_custo: 0 });
    return erro(503, 'sem_chave', `A IA ainda não foi configurada no servidor (falta a chave para ${modelo}).`);
  }
  // O reserva só entra se não for mais caro que o principal: a reserva de custo foi feita pelo principal.
  const nomeReserva = typeof r.modelo_reserva === 'string' && r.modelo_reserva && r.modelo_reserva !== modelo ? r.modelo_reserva : '';
  const caro = (m: string) => { const p = precoDoModelo(m, precos); return Math.max(p.entrada, p.cache_escrita, p.saida); };
  const reserva = nomeReserva && caro(nomeReserva) <= caro(modelo) ? chamarCom(nomeReserva) : null;

  let resultado: Resultado;
  let usado = modelo;
  const statusDe = (e: unknown) => Number((e as { status?: unknown })?.status);
  try {
    try {
      resultado = await principal(PRAZO_PRINCIPAL);
    } catch (e) {
      const sobra = PRAZO_TOTAL - (Date.now() - inicio) / 1000;
      if (!reserva || !TENTAR_RESERVA.includes(statusDe(e)) || sobra < 15) throw e;
      usado = nomeReserva;
      resultado = await reserva(Math.floor(sobra));
    }
  } catch (e) {
    // Erro com código HTTP não é cobrado: a reserva zera. Sem código (conexão caiu, tempo
    // esgotado), não dá para saber se houve cobrança: a reserva fica como custo.
    const status = statusDe(e);
    await registrar({ p_situacao: 'erro', p_custo: Number.isFinite(status) && status > 0 ? 0 : null });
    const [codigo, mensagem] = status === 429 || status === 503 || status === 504
      ? ['servico_ocupado', 'A IA gratuita está sobrecarregada ou sem cota agora. Os candidatos ficam pendentes; tente mais tarde.']
      : ['falha_servico', 'O serviço de IA não respondeu. Os candidatos ficam pendentes, aguardando validação.'];
    return erro(502, codigo, mensagem);
  }

  const usd = custo(resultado, usado, precos);
  await registrar({
    p_situacao: 'ok', p_modelo: resultado.modelo, p_tokens_entrada: resultado.uso.entrada, p_tokens_saida: resultado.uso.saida,
    p_tokens_cache_escrita: resultado.uso.cache_escrita, p_tokens_cache_leitura: resultado.uso.cache_leitura, p_custo: usd,
  });
  const lido = ler(resultado); // { pareceres, aviso } no validador; { itens, aviso } na legenda.
  const s = situacao(r); // Lida antes desta chamada: soma o custo dela.
  const mais = (k: string) => Math.round((Number(s[k]) + usd) * 1e4) / 1e4;
  return resposta(200, {
    ok: true, etapa, ...lido,
    uso: { modelo: resultado.modelo, ...resultado.uso, custo_usd: usd },
    situacao: { ...s, gasto_dia: mais('gasto_dia'), gasto_mes_computador: mais('gasto_mes_computador'), gasto_mes_total: mais('gasto_mes_total') },
  });
}
