// Função `ativar`: troca um código de ativação por um token do computador.
// O token é gerado aqui, devolvido uma única vez e guardado no banco só como hash.

import type { Banco } from './banco.ts';
import { erro, lerCorpo, nomeDoComputador, normalizarCodigo, novoToken, resposta, sha256, versaoDoApp } from './porteiro.ts';

export async function tratarAtivacao(req: Request, banco: Banco): Promise<Response> {
  if (req.method !== 'POST') return erro(405, 'metodo', 'Use POST.');
  const corpo = await lerCorpo(req, 4096);
  if (corpo === 'grande' || corpo === null) return erro(400, 'pedido_invalido', 'Envie um JSON com codigo e nome.');
  const codigo = normalizarCodigo(corpo.codigo);
  const nome = nomeDoComputador(corpo.nome);
  if (!codigo) return erro(400, 'pedido_invalido', 'O código de ativação tem 12 letras e números, como ABCD-EFGH-JKMN.');
  if (!nome) return erro(400, 'pedido_invalido', 'O nome do computador deve ter de 1 a 80 caracteres.');

  const token = novoToken();
  try {
    const r = await banco.rpc('ativar_computador', {
      p_codigo_hash: await sha256(codigo), p_nome: nome, p_token_hash: await sha256(token), p_versao: versaoDoApp(corpo.versao_app),
    });
    if (!r?.ok) {
      return erro(403, 'codigo_invalido', 'Código de ativação inválido, vencido ou já usado. Peça um novo ao administrador.');
    }
    return resposta(200, { ok: true, token, computador_id: r.computador_id, nome: r.nome, rotulo: r.rotulo });
  } catch {
    return erro(503, 'indisponivel', 'O serviço de ativação está fora do ar. Tente de novo em alguns minutos.');
  }
}
