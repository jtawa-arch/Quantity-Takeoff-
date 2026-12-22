"""Leitor de legenda pela IA do servidor BAUEN: liga ao catálogo as linhas que as regras não ligaram.

As regras acham as linhas da legenda (o símbolo e o texto ao lado) e ligam o texto ao catálogo pelo
nome. Quando o texto usa outras palavras ("DET. ÓPTICO ENDEREÇÁVEL"), a linha fica de fora e o
símbolo dela não é procurado na planta. Esta etapa manda essas linhas para a função `ia`, uma vez
por planta: o texto e o recorte do símbolo, com a lista de equipamentos do catálogo. A IA diz qual
equipamento é cada linha, ou "nenhum". Nada do que ela diz é usado direto: cada proposta espera a
aprovação do usuário no resumo do levantamento. O que ele aprovar fica guardado no projeto e passa a
valer nos levantamentos seguintes; linha já decidida não volta para a IA.

Vão para o servidor só o texto da linha, o recorte do símbolo e os nomes dos equipamentos.
"""
import base64
import hashlib
import json

from .. import graphics, servidor
from ..floors import plain
from . import agent, contracts, ia_simulada, names, servidor_ia

VERSAO = 'servidor · legenda-2'
LOTE = 30                                      # O servidor aceita até 30 linhas por chamada.
MAX_EQUIPAMENTOS, MAX_TEXTO = 200, 300
LADO = 140                                     # Recorte do símbolo, em pixels.
CONFIANCA_MINIMA = .8                          # A partir disto, a proposta já vem escolhida na aprovação.
Indisponivel = agent.Indisponivel


def chave(texto):
    """Como uma linha da legenda é guardada nas decisões do projeto: sem acento, maiúsculas, espaços simples."""
    return plain(texto)[:MAX_TEXTO]


dispositivo = names.dispositivo


def pendentes(planta, catalogo, pular=()):
    """Linhas da legenda com símbolo que as regras não ligaram ao catálogo: [(índice, linha)]."""
    return [(n, item) for n, item in enumerate((planta.get('leitura') or {}).get('itens') or [])
            if n not in pular and item.get('simbolos') and not names.da_legenda(item['texto'], catalogo)]


def equipamentos(catalogo):
    return {c['id']: str(c['name'])[:200] or c['id'] for c in sorted(catalogo, key=lambda c: c['id'])[:MAX_EQUIPAMENTOS]}


def _recortes(planta, linhas):
    """PNG do primeiro símbolo de cada linha, com uma folga em volta."""
    largura, altura = planta['largura'], planta['altura']
    quadros = []
    for _, item in linhas:
        c = item['simbolos'][0]
        lado = 1.4*max(c['width']*largura, c['height']*altura, 4.)
        quadros.append(((c['x']+c['width']/2)*largura, (c['y']+c['height']/2)*altura, lado))
    return graphics.crops(planta['arquivo'][0], planta['pagina'], quadros, LADO)


def _ler(resposta, quantos, lista):
    itens = resposta.get('itens') if isinstance(resposta, dict) else None
    modelo = str(((resposta or {}).get('uso') or {}).get('modelo') or '')[:60]
    try:
        saida = {int(i['item']): {'equipamento': str(i['equipamento']), 'confianca': max(0, min(100, int(i['confianca'])))/100,
                                  'motivo': ' '.join(str(i['motivo']).split())[:300] or 'Sem explicação.', 'modelo': modelo} for i in itens}
    except (ValueError, KeyError, TypeError) as erro:
        raise contracts.ForaDoContrato('A resposta do servidor não é o JSON combinado.') from erro
    if sorted(saida) != list(range(1, quantos+1)) or len(itens) != quantos:
        raise contracts.ForaDoContrato('O servidor não respondeu uma vez para cada linha da legenda.')
    if any(p['equipamento'] != 'nenhum' and p['equipamento'] not in lista for p in saida.values()):
        raise contracts.ForaDoContrato('O servidor respondeu um equipamento fora da lista.')
    return saida


def ligar(planta, catalogo, limites, cache=None, avisos=None, pular=(), simulada=False):
    """{índice da linha: proposta} das linhas pendentes de uma planta. Respostas já dadas vêm do cache.

    ``pular``: índices das linhas que o usuário já decidiu. ``simulada``: a IA simulada responde, sem rede."""
    linhas = pendentes(planta, catalogo, pular)
    if not linhas:
        return {}
    if not simulada and not servidor.ativado():
        raise Indisponivel(servidor_ia.MOTIVOS['nao_ativado'])
    lista = equipamentos(catalogo)
    catalogo_marca = hashlib.sha256(json.dumps(lista, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    guardados, prontos, novas = agent._Guardados(cache), {}, []
    for (n, item), png in zip(linhas, _recortes(planta, linhas)):
        texto = ' '.join(item['texto'].split())[:MAX_TEXTO]
        marca = hashlib.sha256('\0'.join([ia_simulada.VERSAO_LEGENDA if simulada else VERSAO, catalogo_marca, texto]).encode()+b'\0'+(png or b'')).hexdigest()
        if (guardado := guardados.ler(marca)):
            prontos[n] = guardado
        else:
            novas.append((n, marca, {'texto': texto, **({'imagem': base64.b64encode(png).decode('ascii')} if png else {})}))
    try:
        for inicio in range(0, len(novas), LOTE):
            lote = novas[inicio:inicio+LOTE]
            limites.confere()
            itens = [i for *_, i in lote]
            resposta = ia_simulada.legenda(itens, lista) if simulada else servidor.ia({'etapa': 'legenda', 'equipamentos': lista, 'itens': itens}, min(150., limites.tempo()))
            limites.registra(float((resposta.get('uso') or {}).get('custo_usd') or 0))
            if resposta.get('aviso') and avisos is not None:
                avisos.append(str(resposta['aviso'])[:200])
            lidos = _ler(resposta, len(lote), lista)
            for k, (n, marca, _) in enumerate(lote, 1):
                guardados.gravar(marca, lidos[k])
                prontos[n] = lidos[k]
    except servidor.Recusa as erro:
        raise Indisponivel(servidor_ia._motivo(erro)) from erro
    return prontos


def sugerido(parecer):
    """A proposta vem marcada na aprovação: um equipamento, com confiança alta."""
    return parecer['equipamento'] != 'nenhum' and parecer['confianca'] >= CONFIANCA_MINIMA
