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

// Prazo por chamada: a função inteira tem cerca de 150 s no Supabase, e o reserva precisa de tempo.
export function criarGemini(chave: string, buscar: typeof fetch = fetch) {
  return async (params: Json, modelo: string, segundos = 60): Promise<Json> => {
    if (!/^gemini-[a-z0-9.-]{1,60}$/.test(modelo)) throw new FalhaGemini(400, 'Nome de modelo inválido.');
    let r: Response, texto: string;
    try {
      r = await buscar(`https://generativelanguage.googleapis.com/v1beta/models/${modelo}:generateContent`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'x-goog-api-key': chave },
        body: JSON.stringify(params),
        signal: AbortSignal.timeout(segundos * 1000),
      });
      texto = await r.text();
    } catch (e) {
      // Tempo esgotado conta como 504: o modelo está lento, vale tentar o reserva.
      const nome = (e as { name?: string })?.name;
      if (nome === 'TimeoutError' || nome === 'AbortError') throw new FalhaGemini(504, `Gemini não respondeu em ${segundos} s.`);
      throw e;
    }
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
