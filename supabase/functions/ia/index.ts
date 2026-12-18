// Edge Function `ia`. Sem JWT do Supabase: quem prova o acesso é o token do computador.
// Chaves nos secrets do projeto: GEMINI_API_KEY (plano grátis do Google AI Studio) e,
// opcionalmente, ANTHROPIC_API_KEY. A tabela config diz qual modelo cada etapa usa.
import Anthropic from 'npm:@anthropic-ai/sdk@1.22.0';
import { chaveDeServidor, criarBanco } from '../_shared/banco.ts';
import { criarGemini } from '../_shared/gemini.ts';
import { tratarIA } from '../_shared/ia.ts';
import type { Json } from '../_shared/porteiro.ts';

const chaveGemini = Deno.env.get('GEMINI_API_KEY') ?? '';
const chaveAnthropic = Deno.env.get('ANTHROPIC_API_KEY') ?? '';
const banco = criarBanco(Deno.env.get('SUPABASE_URL') ?? '', chaveDeServidor((n) => Deno.env.get(n)) ?? '');
// Sem nova tentativa e até 60 s por chamada: a função tem cerca de 150 s no total, e o reserva precisa de tempo.
const anthropic = chaveAnthropic ? new Anthropic({ apiKey: chaveAnthropic, maxRetries: 0, timeout: 60_000 }) : null;

const gemini = chaveGemini ? criarGemini(chaveGemini) : undefined;
const claude = anthropic
  // Pelo endpoint beta, que aceita a reserva em outro modelo quando ela está nos parâmetros.
  ? async (params: Json) => (await anthropic.beta.messages.create(params as never)) as unknown as Json
  : undefined;

Deno.serve((req) => tratarIA(req, { banco, gemini, claude }));
