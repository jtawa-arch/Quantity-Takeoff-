// Edge Function `ativar`. Pública (sem JWT do Supabase): quem prova o acesso é o código de ativação.
import { chaveDeServidor, criarBanco } from '../_shared/banco.ts';
import { tratarAtivacao } from '../_shared/ativar.ts';

const banco = criarBanco(Deno.env.get('SUPABASE_URL') ?? '', chaveDeServidor((n) => Deno.env.get(n)) ?? '');

Deno.serve((req) => tratarAtivacao(req, banco));
