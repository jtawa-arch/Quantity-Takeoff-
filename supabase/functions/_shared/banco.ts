// Chama as funções SQL do porteiro pela API REST do próprio projeto, com a chave de servidor.
// A chave existe só dentro da Edge Function (variável de ambiente que o Supabase injeta).

import type { Json } from './porteiro.ts';

export type Banco = { rpc: (nome: string, args: Json) => Promise<Json | null> };

export class FalhaBanco extends Error {}

// Chaves novas (sb_secret_…) vão só no cabeçalho apikey; as antigas (JWT) vão também em Authorization.
export function cabecalhos(chave: string): Record<string, string> {
  const h: Record<string, string> = { apikey: chave, 'Content-Type': 'application/json' };
  if (!chave.startsWith('sb_')) h.Authorization = `Bearer ${chave}`;
  return h;
}

export function criarBanco(url: string, chave: string, buscar: typeof fetch = fetch): Banco {
  const base = url.replace(/\/+$/, '');
  return {
    async rpc(nome, args) {
      const r = await buscar(`${base}/rest/v1/rpc/${nome}`, { method: 'POST', headers: cabecalhos(chave), body: JSON.stringify(args) });
      if (!r.ok) throw new FalhaBanco(`${nome}: HTTP ${r.status}`);
      const texto = await r.text();
      return texto ? JSON.parse(texto) : null;
    },
  };
}

// A chave de servidor que o Supabase põe no ambiente da função. Projetos novos podem ter só as
// chaves novas, em SUPABASE_SECRET_KEYS (JSON); os antigos têm SUPABASE_SERVICE_ROLE_KEY.
export function chaveDeServidor(ler: (nome: string) => string | undefined): string | null {
  const novas = ler('SUPABASE_SECRET_KEYS');
  if (novas) {
    try {
      const valores = JSON.parse(novas) as Record<string, string>;
      const chave = valores.default ?? Object.values(valores)[0];
      if (typeof chave === 'string' && chave) return chave;
    } catch {
      // Formato inesperado: tenta a chave antiga.
    }
  }
  return ler('SUPABASE_SERVICE_ROLE_KEY') || null;
}
