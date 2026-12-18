// Chamada ao Gemini (Google AI Studio) pela API REST generateContent.
// A chave vem dos secrets do projeto (supabase secrets set GEMINI_API_KEY=…).

import type { Json } from './porteiro.ts';

export class FalhaGemini extends Error {
  status: number;
  constructor(status: number, mensagem: string) {
    super(mensagem);
    this.status = status;
  }
}

export function criarGemini(chave: string, buscar: typeof fetch = fetch, segundos = 110) {
  return async (params: Json, modelo: string): Promise<Json> => {
    if (!/^gemini-[a-z0-9.-]{1,60}$/.test(modelo)) throw new FalhaGemini(400, 'Nome de modelo inválido.');
    const r = await buscar(`https://generativelanguage.googleapis.com/v1beta/models/${modelo}:generateContent`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'x-goog-api-key': chave },
      body: JSON.stringify(params),
      signal: AbortSignal.timeout(segundos * 1000),
    });
    const texto = await r.text();
    if (!r.ok) {
      let detalhe = '';
      try {
        detalhe = String(((JSON.parse(texto) as Json).error as Json | undefined)?.message ?? '').slice(0, 300);
      } catch {
        detalhe = texto.slice(0, 300);
      }
      throw new FalhaGemini(r.status, `Gemini HTTP ${r.status}: ${detalhe}`);
    }
    return JSON.parse(texto) as Json;
  };
}
