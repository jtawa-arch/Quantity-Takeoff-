// Testes das funções `ativar` e `ia`, com banco e Claude simulados.
// Rodar: node --test supabase/functions/tests/   (Node 22.18+ ou 24, que leem TypeScript direto)
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { tratarAtivacao } from '../_shared/ativar.ts';
import { cabecalhos, chaveDeServidor, criarBanco } from '../_shared/banco.ts';
import { tratarIA } from '../_shared/ia.ts';
import { criarGemini } from '../_shared/gemini.ts';
import {
  custo, imagemPng, INSTRUCOES_LEGENDA, INSTRUCOES_VALIDADOR, type Json, lerItensLegenda, lerPareceres, lerPedidoLegenda,
  lerPedidoValidador, normalizarCodigo, novoToken, paraClaude, paraGemini, perguntaLegenda, perguntaValidador, provedor,
  resultadoDoClaude, resultadoDoGemini, sha256, tokenDoPedido,
} from '../_shared/porteiro.ts';

// ---- Ajudantes ----------------------------------------------------------------------------------

function png(largura: number, altura: number): string {
  const b = new Uint8Array(45);
  b.set([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0, 0, 0, 13, 0x49, 0x48, 0x44, 0x52]);
  new DataView(b.buffer).setUint32(16, largura);
  new DataView(b.buffer).setUint32(20, altura);
  return btoa(String.fromCharCode(...b));
}

const PRECOS = {
  'gemini-3.6-flash': { entrada: 0, cache_escrita: 0, cache_leitura: 0, saida: 0 },
  'gemini-3.5-flash-lite': { entrada: 0, cache_escrita: 0, cache_leitura: 0, saida: 0 },
  'claude-haiku-5-5': { entrada: 0.1, cache_escrita: 0.125, cache_leitura: 0.01, saida: 0.5 },
  'claude-sonnet-5-5': { entrada: 2, cache_escrita: 2.5, cache_leitura: 0.1, saida: 10 },
  'claude-opus-5-5': { entrada: 4, cache_escrita: 5, cache_leitura: 0.2, saida: 20 },
};

const EQUIPAMENTOS = { 'SDAI-001': 'Detector de fumaça', 'SDAI-002': 'Acionador manual' };

function pedidoValidador(extra: Json = {}): Json {
  return {
    etapa: 'validador', versao_app: '0.19.0', equipamentos: EQUIPAMENTOS,
    referencias: [{ texto: 'Símbolo de referência de SDAI-001', imagem: png(140, 140) }],
    candidatos: [
      { texto: 'Equipamento atribuído: SDAI-001', imagem: png(224, 224) },
      { texto: 'Equipamento atribuído: SDAI-002\nNome do bloco no CAD: AM', imagem: null },
    ],
    ...extra,
  };
}

function req(corpo: unknown, token?: string, metodo = 'POST'): Request {
  return new Request('https://exemplo.supabase.co/functions/v1/x', {
    method: metodo,
    headers: { 'Content-Type': 'application/json', ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: metodo === 'POST' ? (typeof corpo === 'string' ? corpo : JSON.stringify(corpo)) : undefined,
  });
}

type Chamada = { nome: string; args: Json };

function bancoFalso(respostas: Record<string, (args: Json) => Json | null>) {
  const chamadas: Chamada[] = [];
  return {
    chamadas,
    banco: {
      async rpc(nome: string, args: Json) {
        chamadas.push({ nome, args });
        const f = respostas[nome];
        if (!f) throw new Error(`rpc inesperada: ${nome}`);
        return f(args);
      },
    },
  };
}

const SITUACAO = {
  computador: { id: 'c1', nome: 'PC-01', rotulo: 'Ana' }, ia_habilitada: true,
  gasto_dia: 0.5, limite_dia: 2, gasto_mes_computador: 1, gasto_mes_total: 3, limite_mes_total: 20,
};

function mensagem(pareceres: unknown, extra: Json = {}): Json {
  return {
    model: 'claude-haiku-5-5', stop_reason: 'end_turn',
    content: [{ type: 'thinking', thinking: '' }, { type: 'text', text: JSON.stringify({ pareceres }) }],
    usage: { input_tokens: 1000, output_tokens: 400, cache_creation_input_tokens: 2000, cache_read_input_tokens: 0 },
    ...extra,
  };
}

function respostaGemini(pareceres: unknown, extra: Json = {}): Json {
  return {
    modelVersion: 'gemini-3.6-flash',
    candidates: [{ finishReason: 'STOP', content: { role: 'model', parts: [{ text: 'pensando', thought: true }, { text: JSON.stringify({ pareceres }) }] } }],
    usageMetadata: { promptTokenCount: 3000, cachedContentTokenCount: 1000, candidatesTokenCount: 300, thoughtsTokenCount: 700, totalTokenCount: 4000 },
    ...extra,
  };
}

const BONS = [
  { candidato: 1, equipamento: 'SDAI-001', resultado: 'valido', confianca: 96, motivo: 'Círculo com S, igual à legenda.' },
  { candidato: 2, equipamento: 'nenhum', resultado: 'rejeitado', confianca: 5, motivo: 'É uma porta.' },
];

// ---- Código, token e imagem ---------------------------------------------------------------------

test('código: aceita hífens, minúsculas e confusões de letra; recusa o resto', () => {
  assert.equal(normalizarCodigo('abcd-efgh-jk0m'), 'ABCDEFGHJK0M');
  assert.equal(normalizarCodigo(' ABCD EFGH JKOM '), 'ABCDEFGHJK0M'); // O vira 0
  assert.equal(normalizarCodigo('ABCD-EFGH-JKLM'), 'ABCDEFGHJK1M'); // L vira 1
  assert.equal(normalizarCodigo('ABCD-EFGH-JKU0'), null); // U não existe no alfabeto
  assert.equal(normalizarCodigo('ABCD-EFGH'), null);
  assert.equal(normalizarCodigo(42), null);
});

test('token: forte, no formato esperado e lido só do cabeçalho Bearer', () => {
  const a = novoToken(), b = novoToken();
  assert.match(a, /^qto_[A-Za-z0-9_-]{43}$/);
  assert.notEqual(a, b);
  assert.equal(tokenDoPedido(req({}, a)), a);
  assert.equal(tokenDoPedido(req({})), null);
  assert.equal(tokenDoPedido(req({}, 'qto_curto')), null);
});

test('imagem: só PNG pequeno; tokens pela largura e altura', () => {
  const img = imagemPng(png(224, 140));
  assert.ok(img && img !== 'invalida');
  assert.equal(img.tokens, 8 * 5);
  assert.equal(imagemPng(null), null);
  assert.equal(imagemPng('não é base64!'), 'invalida');
  assert.equal(imagemPng(btoa('GIF89a' + 'x'.repeat(40))), 'invalida');
  assert.equal(imagemPng(png(5000, 10)), 'invalida');
});

// ---- Pedido e pergunta ao modelo ----------------------------------------------------------------

test('pedido do validador: limites e campos obrigatórios', () => {
  assert.equal(typeof lerPedidoValidador(pedidoValidador()), 'object');
  assert.match(lerPedidoValidador(pedidoValidador({ equipamentos: {} })) as string, /equipamentos/);
  assert.match(lerPedidoValidador(pedidoValidador({ candidatos: [] })) as string, /Candidatos/);
  const muitos = Array.from({ length: 21 }, () => ({ texto: 'x', imagem: null }));
  assert.match(lerPedidoValidador(pedidoValidador({ candidatos: muitos })) as string, /de 1 a 20/);
  assert.match(lerPedidoValidador(pedidoValidador({ candidatos: [{ texto: 'x', imagem: 'AAAA' }] })) as string, /PNG/);
  assert.match(lerPedidoValidador(pedidoValidador({ equipamentos: { nenhum: 'x' } })) as string, /inválido/);
});

test('pergunta: prompt do servidor; formato do Gemini e do Claude', () => {
  const q = perguntaValidador(lerPedidoValidador(pedidoValidador()) as never);
  assert.equal(q.sistema, INSTRUCOES_VALIDADOR);
  assert.ok(q.tokens > 400);
  assert.equal(provedor('gemini-3.6-flash'), 'gemini');
  assert.equal(provedor('claude-haiku-5-5'), 'claude');
  assert.equal(provedor('gpt-x'), null);

  const g = paraGemini(q, 'gemini-3.6-flash');
  assert.deepEqual(g.systemInstruction, { parts: [{ text: INSTRUCOES_VALIDADOR }] });
  const partes = (g.contents as Json[])[0].parts as Json[];
  assert.equal((partes[2].inlineData as Json).mimeType, 'image/png'); // lista, texto da referência, imagem
  assert.ok(partes.some((p) => String(p.text).startsWith('Candidato 2')));
  const cfg = g.generationConfig as Json;
  assert.equal(cfg.responseMimeType, 'application/json');
  assert.deepEqual(((cfg.responseJsonSchema as Json).properties as Json).pareceres !== undefined, true);
  assert.equal(cfg.maxOutputTokens, 8192 + 800);

  const c = paraClaude(q, 'claude-haiku-5-5', 'medium');
  const blocos = (c.messages as Json[])[0].content as Json[];
  const marcado = blocos.findIndex((b) => b.cache_control);
  assert.equal(blocos[marcado].type, 'image'); // Último bloco fixo: a imagem da referência.
  assert.equal(blocos.filter((b) => b.cache_control).length, 1);
  assert.equal(c.fallbacks, undefined);
  assert.equal(paraClaude(q, 'claude-sonnet-5-5', 'medium').fallbacks, 'default');
});

// ---- Resposta do modelo e custo -----------------------------------------------------------------

test('pareceres: resposta boa passa; fora do formato vira suspeito (Gemini e Claude)', () => {
  const gemini = lerPareceres(resultadoDoGemini(respostaGemini(BONS), 'gemini-3.6-flash'), 2, EQUIPAMENTOS);
  assert.equal(gemini.aviso, null);
  assert.deepEqual(gemini.pareceres.map((p) => p.resultado), ['valido', 'rejeitado']);
  const claude = lerPareceres(resultadoDoClaude(mensagem(BONS), 'claude-haiku-5-5'), 2, EQUIPAMENTOS);
  assert.equal(claude.pareceres[0].resultado, 'valido');

  const ruim = lerPareceres(resultadoDoGemini(respostaGemini([BONS[0], { ...BONS[1], equipamento: 'SDAI-999' }]), 'g'), 2, EQUIPAMENTOS);
  assert.ok(ruim.aviso);
  assert.deepEqual(ruim.pareceres.map((p) => p.resultado), ['valido', 'suspeito']);
  const repetido = lerPareceres(resultadoDoGemini(respostaGemini([BONS[0], BONS[0]]), 'g'), 2, EQUIPAMENTOS);
  assert.equal(repetido.pareceres[1].resultado, 'suspeito');

  const casos = [
    resultadoDoGemini(respostaGemini([], { candidates: [{ finishReason: 'SAFETY' }] }), 'g'),
    resultadoDoGemini({ promptFeedback: { blockReason: 'PROHIBITED_CONTENT' } }, 'g'),
    resultadoDoGemini(respostaGemini([], { candidates: [{ finishReason: 'MAX_TOKENS', content: { parts: [{ text: '{"parec' }] } }] }), 'g'),
    resultadoDoClaude(mensagem([], { stop_reason: 'refusal' }), 'c'),
    resultadoDoClaude({ content: [{ type: 'text', text: 'não é JSON' }] }, 'c'),
  ];
  for (const r of casos) {
    assert.deepEqual(lerPareceres(r, 2, EQUIPAMENTOS).pareceres.map((x) => x.resultado), ['suspeito', 'suspeito']);
  }
});

test('uso do Gemini: cache separado e raciocínio contado como saída; custo zero no plano grátis', () => {
  const r = resultadoDoGemini(respostaGemini(BONS), 'gemini-3.6-flash');
  assert.deepEqual(r.uso, { entrada: 2000, cache_leitura: 1000, cache_escrita: 0, saida: 1000 });
  assert.equal(custo(r, 'gemini-3.6-flash', PRECOS), 0);
  // Versão com sufixo usa o preço do modelo pedido, não o maior da tabela.
  assert.equal(custo(resultadoDoGemini(respostaGemini(BONS, { modelVersion: 'gemini-3.6-flash-001' }), 'gemini-3.6-flash'), 'gemini-3.6-flash', PRECOS), 0);
});

test('custo do Claude: consumo real; outro modelo ou reserva do serviço contam ao maior preço', () => {
  const haiku = custo(resultadoDoClaude(mensagem(BONS), 'claude-haiku-5-5'), 'claude-haiku-5-5', PRECOS);
  assert.equal(haiku, (1000 * 0.1 + 2000 * 0.125 + 400 * 0.5) / 1e6);
  const trocado = custo(resultadoDoClaude(mensagem(BONS, { model: 'claude-opus-4-8' }), 'claude-sonnet-5-5'), 'claude-sonnet-5-5', PRECOS);
  assert.equal(trocado, (1000 * 4 + 2000 * 5 + 400 * 20) / 1e6);
  const reserva = custo(resultadoDoClaude(mensagem(BONS, { model: 'claude-sonnet-5-5', usage: { input_tokens: 10, output_tokens: 10, iterations: [{ type: 'fallback_message', input_tokens: 10, output_tokens: 10 }] } }), 'claude-sonnet-5-5'), 'claude-sonnet-5-5', PRECOS);
  assert.equal(reserva, (10 * 4 + 10 * 20) / 1e6);
});

test('cliente Gemini: endereço, chave no cabeçalho e erro com o código HTTP', async () => {
  let pedido: { url: string; init: RequestInit } | null = null;
  const ok = criarGemini('chave-teste', (async (url: string, init: RequestInit) => {
    pedido = { url, init };
    return new Response(JSON.stringify(respostaGemini(BONS)));
  }) as typeof fetch);
  await ok({ contents: [] }, 'gemini-3.6-flash');
  assert.equal(pedido!.url, 'https://generativelanguage.googleapis.com/v1beta/models/gemini-3.6-flash:generateContent');
  assert.equal((pedido!.init.headers as Record<string, string>)['x-goog-api-key'], 'chave-teste');
  const cota = criarGemini('k', (async () => new Response('{"error":{"message":"Quota exceeded"}}', { status: 429 })) as typeof fetch);
  await assert.rejects(cota({}, 'gemini-3.6-flash'), (e: { status: number }) => e.status === 429);
  await assert.rejects(ok({}, 'gemini/../x'), /inválido/);
  const lento = criarGemini('k', ((_u: string, init: RequestInit) => new Promise((_ok, falha) => {
    init.signal!.addEventListener('abort', () => falha(init.signal!.reason));
  })) as typeof fetch);
  await assert.rejects(lento({}, 'gemini-3.8-flash', 0.05), (e: { status: number }) => e.status === 504);
});

test('ia: principal lento estoura o prazo e o reserva responde dentro do tempo', async () => {
  const prazos: Record<string, number> = {};
  const { deps } = depsIA(autorizadoCom('gemini-3.8-flash', 'gemini-3.5-flash-lite'), {
    gemini: async (_p: Json, m: string) => {
      if (m === 'gemini-3.8-flash') throw Object.assign(new Error('lento'), { status: 504 });
      return respostaGemini(BONS, { modelVersion: m });
    },
  });
  const original = deps.gemini!;
  deps.gemini = async (p: Json, m: string, segundos?: number) => { prazos[m] = segundos!; return original(p, m); };
  const r = await tratarIA(req(pedidoValidador(), TOKEN), deps as never);
  assert.equal(r.status, 200);
  assert.equal(prazos['gemini-3.8-flash'], 60);
  assert.ok(prazos['gemini-3.5-flash-lite'] >= 70 && prazos['gemini-3.5-flash-lite'] <= 135);
});

// ---- Banco --------------------------------------------------------------------------------------

test('banco: chave nova só no apikey; chave antiga também em Authorization', async () => {
  assert.equal(cabecalhos('sb_secret_x').Authorization, undefined);
  assert.equal(cabecalhos('eyJhbGciOi.x.y').Authorization, 'Bearer eyJhbGciOi.x.y');
  assert.equal(chaveDeServidor((n) => ({ SUPABASE_SECRET_KEYS: '{"default":"sb_secret_a"}', SUPABASE_SERVICE_ROLE_KEY: 'eyJ' } as Record<string, string>)[n]), 'sb_secret_a');
  assert.equal(chaveDeServidor((n) => ({ SUPABASE_SERVICE_ROLE_KEY: 'eyJ' } as Record<string, string>)[n]), 'eyJ');
  let url = '';
  const banco = criarBanco('https://x.supabase.co/', 'sb_secret_a', (async (u: string) => {
    url = u;
    return new Response('{"ok":true}');
  }) as typeof fetch);
  assert.deepEqual(await banco.rpc('ia_autorizar', {}), { ok: true });
  assert.equal(url, 'https://x.supabase.co/rest/v1/rpc/ia_autorizar');
});

// ---- Função ativar ------------------------------------------------------------------------------

test('ativar: devolve o token uma vez e grava só os hashes', async () => {
  const { banco, chamadas } = bancoFalso({ ativar_computador: (a) => ({ ok: true, computador_id: 'c1', nome: a.p_nome, rotulo: 'Ana' }) });
  const r = await tratarAtivacao(req({ codigo: 'abcd-efgh-jk0m', nome: '  PC  Projetos 01 ', versao_app: '0.19.0' }), banco);
  assert.equal(r.status, 200);
  const corpo = await r.json();
  assert.match(corpo.token, /^qto_/);
  assert.equal(corpo.nome, 'PC Projetos 01');
  const args = chamadas[0].args;
  assert.equal(args.p_codigo_hash, await sha256('ABCDEFGHJK0M'));
  assert.equal(args.p_token_hash, await sha256(corpo.token));
  assert.ok(!JSON.stringify(args).includes(corpo.token));
  assert.equal(args.p_versao, '0.19.0');
});

test('ativar: código recusado, pedido ruim e banco fora do ar', async () => {
  const recusado = bancoFalso({ ativar_computador: () => ({ ok: false, erro: 'codigo_invalido' }) });
  assert.equal((await tratarAtivacao(req({ codigo: 'ABCD-EFGH-JK0M', nome: 'PC' }), recusado.banco)).status, 403);
  const nenhum = bancoFalso({});
  assert.equal((await tratarAtivacao(req({ codigo: '123', nome: 'PC' }), nenhum.banco)).status, 400);
  assert.equal((await tratarAtivacao(req({ codigo: 'ABCD-EFGH-JK0M', nome: '' }), nenhum.banco)).status, 400);
  assert.equal((await tratarAtivacao(req('não é json'), nenhum.banco)).status, 400);
  assert.equal((await tratarAtivacao(req(null, undefined, 'GET'), nenhum.banco)).status, 405);
  assert.equal(nenhum.chamadas.length, 0);
  const fora = { rpc: async () => { throw new Error('rede'); } };
  assert.equal((await tratarAtivacao(req({ codigo: 'ABCD-EFGH-JK0M', nome: 'PC' }), fora)).status, 503);
});

// ---- Função ia ----------------------------------------------------------------------------------

const TOKEN = 'qto_' + 'A'.repeat(43);

type Opcoes = { gemini?: (p: Json, m: string) => Promise<Json>; claude?: (p: Json) => Promise<Json>; semChaves?: boolean };

function depsIA(autorizar: (a: Json) => Json | null, opcoes: Opcoes = {}) {
  const falso = bancoFalso({ ia_autorizar: autorizar, ia_registrar: () => null });
  const pedidos: Json[] = [];
  const deps = {
    banco: falso.banco,
    gemini: opcoes.semChaves ? undefined : async (p: Json, m: string) => {
      pedidos.push({ ...p, modelo: m });
      return opcoes.gemini ? opcoes.gemini(p, m) : respostaGemini(BONS);
    },
    claude: opcoes.semChaves ? undefined : async (p: Json) => {
      pedidos.push(p);
      return opcoes.claude ? opcoes.claude(p) : mensagem(BONS);
    },
  };
  return { deps, chamadas: falso.chamadas, pedidos };
}

const autorizadoCom = (modelo: string, modelo_reserva: string | null = null) => (a: Json) => a.p_tokens_entrada == null
  ? { ok: true, ...SITUACAO }
  : { ok: true, uso_id: 7, modelo, modelo_reserva, esforco: 'medium', reserva: 0, precos: PRECOS, ...SITUACAO };
const autorizado = autorizadoCom('gemini-3.6-flash');

test('ia: sem token ou com token desconhecido, recusa sem chamar a IA', async () => {
  const { deps, pedidos } = depsIA(() => ({ ok: false, erro: 'nao_ativado' }));
  assert.equal((await tratarIA(req(pedidoValidador()), deps)).status, 401);
  assert.equal((await tratarIA(req(pedidoValidador(), TOKEN), deps)).status, 401);
  assert.equal(pedidos.length, 0);
});

test('ia: computador desativado e limites viram avisos claros', async () => {
  for (const [codigo, status] of [['desativado', 403], ['limite_diario', 429], ['limite_mensal', 429], ['muitas_chamadas', 429], ['ia_desligada', 503]] as const) {
    const { deps, pedidos } = depsIA(() => ({ ok: false, erro: codigo, ...SITUACAO }));
    const r = await tratarIA(req(pedidoValidador(), TOKEN), deps);
    assert.equal(r.status, status, codigo);
    const corpo = await r.json();
    assert.equal(corpo.erro, codigo);
    assert.ok(corpo.mensagem);
    assert.equal(pedidos.length, 0);
  }
});

test('ia: status devolve o uso do computador sem chamar a IA', async () => {
  const { deps, chamadas, pedidos } = depsIA(autorizado);
  const r = await tratarIA(req({ etapa: 'status', versao_app: '0.19.0' }, TOKEN), deps);
  assert.equal(r.status, 200);
  const corpo = await r.json();
  assert.equal(corpo.situacao.gasto_mes_computador, 1);
  assert.equal(chamadas[0].args.p_token_hash, await sha256(TOKEN));
  assert.equal(chamadas[0].args.p_tokens_entrada, undefined);
  assert.equal(pedidos.length, 0);
});

test('ia: validador pelo Gemini grátis reserva, chama o modelo da config e registra custo zero', async () => {
  const { deps, chamadas, pedidos } = depsIA(autorizado);
  const r = await tratarIA(req(pedidoValidador(), TOKEN), deps);
  assert.equal(r.status, 200);
  const corpo = await r.json();
  assert.deepEqual(corpo.pareceres.map((p: Json) => p.resultado), ['valido', 'rejeitado']);
  assert.equal(pedidos[0].modelo, 'gemini-3.6-flash');
  assert.ok(pedidos[0].generationConfig);
  assert.ok((chamadas[0].args.p_tokens_entrada as number) > 0);
  const registro = chamadas.find((c) => c.nome === 'ia_registrar')!.args;
  assert.equal(registro.p_uso_id, 7);
  assert.equal(registro.p_situacao, 'ok');
  assert.equal(registro.p_custo, 0);
  assert.equal(registro.p_tokens_entrada, 2000);
  assert.equal(corpo.uso.custo_usd, 0);
  assert.ok(!JSON.stringify(chamadas).includes(TOKEN));
});

test('ia: com um modelo Claude na config, usa o Claude e cobra pelo consumo', async () => {
  const { deps, chamadas, pedidos } = depsIA(autorizadoCom('claude-haiku-5-5'));
  const r = await tratarIA(req(pedidoValidador(), TOKEN), deps);
  assert.equal(r.status, 200);
  assert.equal(pedidos[0].model, 'claude-haiku-5-5');
  const registro = chamadas.find((c) => c.nome === 'ia_registrar')!.args;
  assert.equal(registro.p_custo, (1000 * 0.1 + 2000 * 0.125 + 400 * 0.5) / 1e6);
});

test('ia: falha do serviço zera a reserva quando há código HTTP e a mantém quando não há', async () => {
  const cota = depsIA(autorizado, { gemini: async () => { throw Object.assign(new Error('x'), { status: 429 }); } });
  const r = await tratarIA(req(pedidoValidador(), TOKEN), cota.deps);
  assert.equal(r.status, 502);
  assert.equal((await r.json()).erro, 'servico_ocupado');
  assert.equal(cota.chamadas.find((c) => c.nome === 'ia_registrar')!.args.p_custo, 0);
  const semStatus = depsIA(autorizado, { gemini: async () => { throw new Error('conexão caiu'); } });
  assert.equal((await tratarIA(req(pedidoValidador(), TOKEN), semStatus.deps)).status, 502);
  assert.equal(semStatus.chamadas.find((c) => c.nome === 'ia_registrar')!.args.p_custo, null);
});

test('ia: modelo sobrecarregado ou sem cota passa para o reserva; erro de pedido não', async () => {
  const sobrecarga = async (_p: Json, m: string) => {
    if (m === 'gemini-3.6-flash') throw Object.assign(new Error('alta demanda'), { status: 503 });
    return respostaGemini(BONS, { modelVersion: m });
  };
  const { deps, chamadas, pedidos } = depsIA(autorizadoCom('gemini-3.6-flash', 'gemini-3.5-flash-lite'), { gemini: sobrecarga });
  const r = await tratarIA(req(pedidoValidador(), TOKEN), deps);
  assert.equal(r.status, 200);
  assert.deepEqual(pedidos.map((p) => p.modelo), ['gemini-3.6-flash', 'gemini-3.5-flash-lite']);
  assert.equal((await r.json()).uso.modelo, 'gemini-3.5-flash-lite');
  assert.equal(chamadas.find((c) => c.nome === 'ia_registrar')!.args.p_modelo, 'gemini-3.5-flash-lite');

  const ruim = depsIA(autorizadoCom('gemini-3.6-flash', 'gemini-3.5-flash-lite'), { gemini: async () => { throw Object.assign(new Error('x'), { status: 400 }); } });
  assert.equal((await tratarIA(req(pedidoValidador(), TOKEN), ruim.deps)).status, 502);
  assert.equal(ruim.pedidos.length, 1);

  // Reserva mais cara que o principal (Claude pago atrás de um Gemini grátis): não usa.
  const caro = depsIA(autorizadoCom('gemini-3.6-flash', 'claude-sonnet-5-5'), { gemini: async () => { throw Object.assign(new Error('x'), { status: 503 }); } });
  const rc = await tratarIA(req(pedidoValidador(), TOKEN), caro.deps);
  assert.equal(rc.status, 502);
  assert.equal((await rc.json()).erro, 'servico_ocupado');
  assert.equal(caro.pedidos.length, 1);
});

test('ia: sem a chave do fornecedor, libera a reserva e avisa', async () => {
  const { deps, chamadas, pedidos } = depsIA(autorizado, { semChaves: true });
  const r = await tratarIA(req(pedidoValidador(), TOKEN), deps);
  assert.equal(r.status, 503);
  assert.equal((await r.json()).erro, 'sem_chave');
  assert.equal(chamadas.find((c) => c.nome === 'ia_registrar')!.args.p_custo, 0);
  assert.equal(pedidos.length, 0);
});

test('ia: pedido inválido, etapa futura e corpo grande', async () => {
  const { deps, pedidos } = depsIA(autorizado);
  assert.equal((await tratarIA(req(pedidoValidador({ candidatos: [] }), TOKEN), deps)).status, 400);
  assert.equal((await tratarIA(req({ etapa: 'legenda' }, TOKEN), deps)).status, 400);
  assert.equal((await tratarIA(req({ etapa: 'coerencia' }, TOKEN), deps)).status, 501);
  assert.equal((await tratarIA(req({ etapa: 'qualquer' }, TOKEN), deps)).status, 400);
  const grande = new Request('https://x/functions/v1/ia', { method: 'POST', headers: { Authorization: `Bearer ${TOKEN}`, 'content-length': String(9 * 1024 * 1024) }, body: '{}' });
  assert.equal((await tratarIA(grande, deps)).status, 413);
  assert.equal(pedidos.length, 0);
});

// ---- Leitor de legenda --------------------------------------------------------------------------

function pedidoLegenda(extra: Json = {}): Json {
  return {
    etapa: 'legenda', versao_app: '0.19.0', equipamentos: EQUIPAMENTOS,
    itens: [
      { texto: 'DET. ÓPTICO DE FUMAÇA ENDEREÇÁVEL', imagem: png(140, 140) },
      { texto: 'HIDRANTE DE PAREDE', imagem: png(140, 140) },
    ],
    ...extra,
  };
}

const LIDOS = [
  { item: 1, equipamento: 'SDAI-001', confianca: 93, motivo: 'É o detector de fumaça, com outro nome.' },
  { item: 2, equipamento: 'nenhum', confianca: 97, motivo: 'Hidrante é de outro sistema.' },
];

function geminiCom(corpo: Json, extra: Json = {}): Json {
  return { modelVersion: 'gemini-3.6-flash', candidates: [{ finishReason: 'STOP', content: { parts: [{ text: JSON.stringify(corpo) }] } }], usageMetadata: { promptTokenCount: 900, candidatesTokenCount: 120 }, ...extra };
}

test('legenda: pedido, pergunta e esquema', () => {
  assert.equal(typeof lerPedidoLegenda(pedidoLegenda()), 'object');
  assert.match(lerPedidoLegenda(pedidoLegenda({ itens: [] })) as string, /Itens da legenda/);
  assert.match(lerPedidoLegenda(pedidoLegenda({ itens: Array.from({ length: 31 }, () => ({ texto: 'x' })) })) as string, /de 1 a 30/);
  assert.match(lerPedidoLegenda(pedidoLegenda({ equipamentos: { 'a b': 'x' } })) as string, /inválido/);
  const q = perguntaLegenda(lerPedidoLegenda(pedidoLegenda()) as never);
  assert.equal(q.sistema, INSTRUCOES_LEGENDA);
  assert.equal(q.candidatos, 2);
  assert.deepEqual(q.partes.filter((p) => 'texto' in p).map((p) => (p as { texto: string }).texto.split('\n')[0]),
    ['Equipamentos possíveis (código: nome):', 'Linha 1', 'Linha 2', 'Diga o equipamento de cada linha, de 1 a 2.']);
  assert.equal(q.partes.filter((p) => 'png' in p).length, 2);
  const itens = (q.esquema.properties as Json).itens as Json;
  assert.deepEqual(((itens.items as Json).properties as Json).equipamento, { type: 'string', enum: ['SDAI-001', 'SDAI-002', 'nenhum'] });
  const g = paraGemini(q, 'gemini-3.6-flash');
  assert.equal(((g.generationConfig as Json).responseJsonSchema), q.esquema);
});

test('legenda: resposta conferida; fora do formato vira "nenhum"', () => {
  const base = { modelo: 'gemini-3.6-flash', uso: { entrada: 0, saida: 0, cache_escrita: 0, cache_leitura: 0 }, trocado: false, passos: [] };
  const ok = lerItensLegenda({ ...base, texto: JSON.stringify({ itens: LIDOS }), parada: 'ok' }, 2, EQUIPAMENTOS);
  assert.deepEqual(ok, { itens: LIDOS, aviso: null });
  const ruim = lerItensLegenda({ ...base, texto: JSON.stringify({ itens: [{ ...LIDOS[0], equipamento: 'XPTO' }, LIDOS[1]] }), parada: 'ok' }, 2, EQUIPAMENTOS);
  assert.deepEqual(ruim.itens.map((i) => i.equipamento), ['nenhum', 'nenhum']);
  assert.match(ruim.aviso!, /fora do formato/);
  assert.deepEqual(lerItensLegenda({ ...base, texto: '', parada: 'recusa' }, 1, EQUIPAMENTOS).itens[0].equipamento, 'nenhum');
  assert.match(lerItensLegenda({ ...base, texto: 'não é json', parada: 'ok' }, 1, EQUIPAMENTOS).aviso!, /fora do formato/);
});

test('ia: etapa legenda passa pelo porteiro e devolve os itens', async () => {
  const { deps, chamadas, pedidos } = depsIA(autorizado, { gemini: async () => geminiCom({ itens: LIDOS }) });
  const r = await tratarIA(req(pedidoLegenda(), TOKEN), deps);
  assert.equal(r.status, 200);
  const corpo = await r.json();
  assert.deepEqual(corpo.itens, LIDOS);
  assert.equal(corpo.etapa, 'legenda');
  assert.equal(corpo.aviso, null);
  assert.equal('pareceres' in corpo, false);
  assert.equal(chamadas[0].args.p_etapa, 'legenda');
  assert.equal((pedidos[0].systemInstruction as Json & { parts: Json[] }).parts[0].text, INSTRUCOES_LEGENDA);
  assert.equal(chamadas.find((c) => c.nome === 'ia_registrar')!.args.p_situacao, 'ok');
  assert.equal((await tratarIA(req(pedidoLegenda({ itens: [{ texto: 'x', imagem: 'AAAA' }] }), TOKEN), deps)).status, 400);
});
