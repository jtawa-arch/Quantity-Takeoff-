// Roda a migração num Postgres em memória (PGlite) e confere as funções do porteiro.
// Precisa do PGlite, que não faz parte do app: instale fora do projeto ou sem salvar.
//   npm install --no-save @electric-sql/pglite
//   node supabase/tests/migracao.test.mjs
import { PGlite } from '@electric-sql/pglite';
import { readdirSync, readFileSync } from 'node:fs';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';

const sha = (t) => createHash('sha256').update(t).digest('hex');
const db = new PGlite();
// Todas as migrações da pasta, em ordem, como o `supabase db push` faz.
const pasta = new URL('../migrations/', import.meta.url);
const migracoes = readdirSync(pasta).filter((n) => n.endsWith('.sql')).sort().map((n) => readFileSync(new URL(n, pasta), 'utf8'));

// O que o Supabase já tem: os papéis e o schema storage.
await db.exec(`
  create role anon nologin; create role authenticated nologin; create role service_role nologin bypassrls;
  create schema storage; create table storage.buckets (id text primary key, name text not null, public boolean default false);
  grant usage on schema public to anon, authenticated, service_role;
  grant all on all tables in schema public to anon, authenticated, service_role;
  alter default privileges in schema public grant all on tables to anon, authenticated, service_role;
  alter default privileges in schema public grant all on functions to anon, authenticated, service_role;
`);
for (const m of migracoes) await db.exec(m);
console.log(`${migracoes.length} migrações aplicadas`);

const como = async (papel, sql, params = []) => {
  await db.exec(`set role ${papel}`);
  try { return (await db.query(sql, params)).rows; } finally { await db.exec('reset role'); }
};
const rpc = async (sql, params) => (await como('service_role', sql, params))[0];
let ok = 0;
const teste = async (nome, f) => { await f(); ok++; console.log('ok -', nome); };

await teste('anon e authenticated não leem tabelas nem chamam funções', async () => {
  for (const papel of ['anon', 'authenticated']) {
    for (const t of ['computadores', 'codigos_ativacao', 'uso_ia', 'config']) {
      await assert.rejects(como(papel, `select * from public.${t}`), /permission denied/);
    }
    await assert.rejects(como(papel, `select public.ativar_computador('a','b','c','d')`), /permission denied/);
    await assert.rejects(como(papel, `select public.ia_autorizar('a','b','c')`), /permission denied/);
  }
});

await teste('RLS ligado nas quatro tabelas e bucket público criado', async () => {
  const r = await db.query(`select relname, relrowsecurity from pg_class where relname in ('computadores','codigos_ativacao','uso_ia','config')`);
  assert.equal(r.rows.length, 4);
  assert.ok(r.rows.every((x) => x.relrowsecurity));
  const b = await db.query(`select * from storage.buckets`);
  assert.deepEqual(b.rows, [{ id: 'atualizacoes', name: 'atualizacoes', public: true }]);
  const p = await db.query(`select count(*)::int n from pg_policies where schemaname = 'public'`);
  assert.equal(p.rows[0].n, 0);
});

const codigo = sha('ABCDEFGHJK0M'), token = sha('qto_token1');
await como('service_role', `insert into codigos_ativacao (codigo_hash, rotulo, expira_em) values ($1, 'Ana', now() + interval '7 days'), ($2, 'Vencido', now() - interval '1 minute')`, [codigo, sha('VENCIDO00000')]);

await teste('ativar: uso único, código vencido recusado', async () => {
  const r = (await rpc(`select ativar_computador($1, 'PC-01', $2, '0.19.0') r`, [codigo, token])).r;
  assert.equal(r.ok, true);
  assert.equal(r.rotulo, 'Ana');
  assert.equal((await rpc(`select ativar_computador($1, 'PC-02', $2, '') r`, [codigo, sha('outro')])).r.ok, false);
  assert.equal((await rpc(`select ativar_computador($1, 'PC-03', $2, '') r`, [sha('VENCIDO00000'), sha('outro2')])).r.ok, false);
  assert.equal((await rpc(`select ativar_computador($1, 'PC-04', $2, '') r`, [sha('NAOEXISTE000'), sha('outro3')])).r.ok, false);
  const c = await como('service_role', `select nome, rotulo, versao_app from computadores`);
  assert.deepEqual(c, [{ nome: 'PC-01', rotulo: 'Ana', versao_app: '0.19.0' }]);
  const usado = await como('service_role', `select usado_em is not null u, computador_id is not null c from codigos_ativacao where codigo_hash = $1`, [codigo]);
  assert.deepEqual(usado, [{ u: true, c: true }]);
});

const autorizar = async (tok, tokens = null, saida = null, etapa = 'validador') =>
  (await rpc(`select ia_autorizar($1, '0.19.1', $2, $3, $4) r`, [tok, etapa, tokens, saida])).r;

await teste('status: situação sem reservar nada', async () => {
  const r = await autorizar(token);
  assert.equal(r.ok, true);
  assert.equal(r.computador.nome, 'PC-01');
  assert.equal(Number(r.gasto_dia), 0);
  assert.equal(r.uso_id, undefined);
  assert.equal((await como('service_role', `select count(*)::int n from uso_ia`))[0].n, 0);
  assert.equal((await como('service_role', `select versao_app from computadores`))[0].versao_app, '0.19.1');
});

await teste('token desconhecido e etapa sem modelo', async () => {
  assert.equal((await autorizar(sha('desconhecido'))).erro, 'nao_ativado');
  assert.equal((await autorizar(token, 100, 100, 'inventada')).erro, 'etapa_desconhecida');
});

await teste('configuração inicial: Gemini grátis, modelo principal e reserva por etapa, preço zero', async () => {
  const r = await autorizar(token, 10000, 9000);
  assert.equal(r.ok, true);
  assert.equal(r.modelo, 'gemini-3.5-flash-lite');
  assert.equal(r.modelo_reserva, 'gemini-3.6-flash');
  assert.equal(Number(r.reserva), 0);
  const cfg = (await como('service_role', `select modelos, precos from config`))[0];
  assert.equal(cfg.modelos.validador_revisao.modelo, 'gemini-3.6-flash');
  assert.equal(cfg.modelos.validador_revisao.reserva, 'gemini-3.5-flash-lite');
  assert.equal(cfg.precos['gemini-3-flash-preview'].saida, 0);
  assert.ok(cfg.precos['claude-haiku-5-5']); // Preços do Claude continuam, para uma troca futura.
  await rpc(`select ia_registrar($1, 'ok', 'gemini-3.5-flash-lite', 2000, 1000, 0, 1000, 0)`, [r.uso_id]);
  // Daqui em diante, os testes de custo usam um modelo pago.
  await como('service_role', `update config set modelos = jsonb_set(modelos, '{validador,modelo}', '"claude-haiku-5-5"')`);
});

await teste('reserva pelo pior caso e troca pelo custo real', async () => {
  const r = await autorizar(token, 10000, 3000); // Haiku: 10000 × 0,125 + 3000 × 0,5 = 2750 / 1e6
  assert.equal(r.ok, true);
  assert.equal(r.modelo, 'claude-haiku-5-5');
  assert.equal(r.esforco, 'medium');
  assert.equal(Number(r.reserva), 0.00275);
  await rpc(`select ia_registrar($1, 'ok', 'claude-haiku-5-5', 1000, 400, 2000, 0, 0.00055)`, [r.uso_id]);
  const u = await como('service_role', `select situacao, tokens_entrada, tokens_saida, tokens_cache_escrita, custo_estimado::float c from uso_ia where id = $1`, [r.uso_id]);
  assert.deepEqual(u, [{ situacao: 'ok', tokens_entrada: 1000, tokens_saida: 400, tokens_cache_escrita: 2000, c: 0.00055 }]);
  // Registrar de novo não muda nada: só reserva aberta é trocada.
  await rpc(`select ia_registrar($1, 'erro', null, 0, 0, 0, 0, 0)`, [r.uso_id]);
  assert.equal((await como('service_role', `select situacao from uso_ia where id = $1`, [r.uso_id]))[0].situacao, 'ok');
  // Erro sem custo informado mantém a reserva.
  const r2 = await autorizar(token, 10000, 3000);
  await rpc(`select ia_registrar($1, 'erro', null, 0, 0, 0, 0, null)`, [r2.uso_id]);
  assert.equal((await como('service_role', `select custo_estimado::float c from uso_ia where id = $1`, [r2.uso_id]))[0].c, 0.00275);
});

await teste('limite diário conta as reservas abertas (limites em centavos)', async () => {
  await como('service_role', `update config set limite_diario_por_computador = 0.50`);
  const a = await autorizar(token, 1000000, 300000); // reserva 0,275: 0,0033 + 0,275 = 0,2783 ≤ 0,50
  assert.equal(a.ok, true);
  assert.equal(Number(a.reserva), 0.275);
  const b = await autorizar(token, 1000000, 300000); // 0,2783 + 0,275 = 0,5533 passaria de 0,50
  assert.equal(b.erro, 'limite_diario');
  await como('service_role', `update config set limite_diario_por_computador = 2`);
});

await teste('limite mensal vale para todos os computadores', async () => {
  await como('service_role', `update config set limite_custo_mensal_total = 0.01`);
  assert.equal((await autorizar(token, 10000, 3000)).erro, 'limite_mensal');
  await como('service_role', `update config set limite_custo_mensal_total = 20`);
});

await teste('limite por minuto', async () => {
  await como('service_role', `update config set limite_por_minuto = 4`);
  assert.equal((await autorizar(token, 10, 10)).erro, 'muitas_chamadas'); // já há 4 chamadas neste minuto
  await como('service_role', `update config set limite_por_minuto = 30`);
});

await teste('modelo fora da tabela de preços reserva pelo maior preço', async () => {
  await como('service_role', `update config set modelos = jsonb_set(modelos, '{validador,modelo}', '"claude-novo"')`);
  const r = await autorizar(token, 1000, 1000); // maior: 6.25 de cache_escrita e 25 de saída
  assert.equal(Number(r.reserva), (1000 * 6.25 + 1000 * 25) / 1e6);
  await como('service_role', `update config set modelos = jsonb_set(modelos, '{validador,modelo}', '"claude-haiku-5-5"')`);
});

await teste('IA desligada e computador desativado', async () => {
  await como('service_role', `update config set ia_habilitada = false`);
  assert.equal((await autorizar(token, 10, 10)).erro, 'ia_desligada');
  assert.equal((await autorizar(token)).ok, true); // A situação continua visível.
  await como('service_role', `update config set ia_habilitada = true`);
  await como('service_role', `update computadores set ativo = false`);
  assert.equal((await autorizar(token)).erro, 'desativado');
  await como('service_role', `update computadores set ativo = true`);
});

await teste('uso do mês por computador e por modelo', async () => {
  const r = (await rpc(`select uso_do_mes(null) r`)).r;
  assert.ok(r.chamadas >= 4);
  assert.ok(r.reservas_abertas >= 1);
  assert.equal(r.por_computador[0].nome, 'PC-01');
  assert.ok(r.por_modelo.some((m) => m.modelo === 'claude-haiku-5-5'));
  const passado = (await rpc(`select uso_do_mes('2020-01-01') r`)).r;
  assert.equal(passado.chamadas, 0);
  assert.equal(Number(passado.total), 0);
});

await teste('não dá para apagar computador com uso registrado', async () => {
  await assert.rejects(como('service_role', `delete from computadores`), /foreign key|violates/);
});

console.log(`\n${ok} testes passaram`);
