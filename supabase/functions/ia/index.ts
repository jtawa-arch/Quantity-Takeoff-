// Edge Function `ia`. Sem JWT do Supabase: quem prova o acesso é o token do computador.
// A chave da Anthropic vem dos secrets do projeto (supabase secrets set ANTHROPIC_API_KEY=…).
import Anthropic from 'npm:@anthropic-ai/sdk@1.22.0';
import { chaveDeServidor, criarBanco } from '../_shared/banco.ts';
import { tratarIA } from '../_shared/ia.ts';
import type { Json } from '../_shared/porteiro.ts';

const chaveAnthropic = Deno.env.get('ANTHROPIC_API_KEY') ?? '';
const banco = criarBanco(Deno.env.get('SUPABASE_URL') ?? '', chaveDeServidor((n) => Deno.env.get(n)) ?? '');
// Uma nova tentativa no máximo, e menos de 2 minutos por chamada: a função tem limite de tempo.
const cliente = chaveAnthropic ? new Anthropic({ apiKey: chaveAnthropic, maxRetries: 1, timeout: 110_000 }) : null;

async function claude(params: Json): Promise<Json> {
  // Pelo endpoint beta, que aceita a reserva em outro modelo quando ela está nos parâmetros.
  const mensagem = await cliente!.beta.messages.create(params as never);
  return mensagem as unknown as Json;
}

Deno.serve((req) => tratarIA(req, { banco, claude, temChave: cliente !== null }));
