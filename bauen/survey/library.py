"""Biblioteca do levantamento: todos os símbolos conhecidos do projeto e de onde veio cada um.

Vem de três lugares: as amostras de "Meus símbolos", a legenda de cada prancha e, no DXF, os
blocos que o usuário já classificou. Nenhum deles é cadastrado à mão aqui.
"""
from collections import Counter
import hashlib
import json
import os
from pathlib import Path

from .. import cad_search
from ..sheet import open_sheet
from . import legend, names

POR_EQUIPAMENTO = 4            # Desenhos diferentes do mesmo equipamento em uma legenda.
DO_USUARIO = ('amostra', 'marcacao')   # Ensinados pela pessoa: em Meus símbolos ou marcando à mão.


def _versao():
    """Muda com o código da leitura: resultado antigo não volta do cache."""
    aqui = Path(__file__).resolve().parent
    try:
        return hashlib.sha256((aqui/'legend.py').read_bytes()+(aqui.parent/'sheet.py').read_bytes()).hexdigest()[:16]
    except OSError:
        from .. import __version__
        return __version__


VERSAO = _versao()


def leitura(caminho, sha, pagina, cache=None):
    """O que a prancha tem fora da planta, em frações da página: itens da legenda e regiões sem contagem."""
    guardado = Path(cache)/f'{sha}-{pagina}-{VERSAO}.json' if cache else None
    if guardado:
        try:
            return json.loads(guardado.read_text('utf8'))
        except (OSError, ValueError):
            pass
    folha = open_sheet(caminho, pagina, sha)
    lido, largura, altura = legend.ler(folha), folha.width, folha.height

    def fracao(q):
        x0, y0, x1, y1 = max(0., q[0]/largura), max(0., q[1]/altura), min(1., q[2]/largura), min(1., q[3]/altura)
        return {'x': round(x0, 7), 'y': round(y0, 7), 'width': round(x1-x0, 7), 'height': round(y1-y0, 7)}
    saida = {'largura': largura, 'altura': altura, 'escala': lido['escala'], 'util': fracao(lido['util']), 'tracos': len(folha), 'palavras': len(folha.words),
             'itens': [{'texto': i['texto'][:300], 'simbolos': [fracao((s[0]-.6, s[1]-.6, s[2]+.6, s[3]+.6)) for s in i['simbolos'][:POR_EQUIPAMENTO]]} for i in lido['itens']],
             **{nome: [fracao(q) for q in lido[nome]] for nome in ('legenda', 'notas', 'carimbo')}}
    if guardado:
        parte = guardado.with_suffix(f'.{os.getpid()}.tmp')
        try:
            guardado.parent.mkdir(parents=True, exist_ok=True)
            parte.write_text(json.dumps(saida, ensure_ascii=False), 'utf8')
            os.replace(parte, guardado)
            for velho in sorted(guardado.parent.glob('*.json'), key=lambda f: f.stat().st_mtime, reverse=True)[300:]:
                velho.unlink(missing_ok=True)
        except OSError:                        # Sem cache a leitura continua valendo.
            parte.unlink(missing_ok=True)
    return saida


def da_legenda(planta, catalogo, decididas=None):
    """Símbolos da legenda de uma planta já ligados ao catálogo, e os itens de alarme que ele não tem.

    ``decididas``: {índice da linha: equipamento} das linhas que as regras não ligaram e o usuário
    aprovou; None no lugar do equipamento é uma linha que ele mandou não usar."""
    simbolos, sem_catalogo, vistos, decididas = [], [], Counter(), decididas or {}
    for indice, item in enumerate(planta['leitura']['itens']):
        equipamento = names.da_legenda(item['texto'], catalogo) or decididas.get(indice)
        if not equipamento and indice in decididas:
            continue
        if not equipamento:
            if names.parece_sdai(item['texto']):
                sem_catalogo.append(item['texto'])
            continue
        for caixa in item['simbolos']:
            vistos[equipamento] += 1
            if vistos[equipamento] <= POR_EQUIPAMENTO:
                simbolos.append({'id': f"legenda:{planta['id']}:{planta['pagina']}:{len(simbolos)}", 'fonte': 'legenda', 'equipamento': equipamento,
                                 'planta': planta['id'], 'pagina': planta['pagina'], 'arquivo': planta['arquivo'], 'caixa': caixa, 'texto': item['texto']})
    return simbolos, sem_catalogo


def para_planta(simbolos, planta):
    """Símbolos que valem para a planta: amostras, a legenda dela e, do que falta nela, a das outras."""
    amostras = [s for s in simbolos if s['fonte'] in DO_USUARIO]
    propria = [s for s in simbolos if s['fonte'] == 'legenda' and s['planta'] == planta['id'] and s['pagina'] == planta['pagina']]
    tem = {s['equipamento'] for s in propria}
    outras = [s for s in simbolos if s['fonte'] == 'legenda' and s not in propria and s['equipamento'] not in tem]
    return amostras+propria+outras


def blocos_classificados(arquivos):
    """Blocos do CAD que o usuário já ligou a um equipamento: {'nome': {nome: equipamento}, 'desenho': {…}}.

    ``arquivos``: [(leitura do DXF, [(bloco, equipamento)…])].
    """
    votos = {'nome': {}, 'desenho': {}}
    for indice, marcas in arquivos:
        for bloco, equipamento in marcas:
            dados = indice['blocks'].get(bloco, {})
            for tipo, valor in (('nome', dados.get('name', bloco)), ('desenho', dados.get('shape'))):
                if valor:
                    votos[tipo].setdefault(valor, Counter())[equipamento] += 1
    # Bloco usado para equipamentos diferentes não decide nada sozinho.
    return {tipo: {valor: contagem.most_common(1)[0][0] for valor, contagem in valores.items()
                   if contagem.most_common(1)[0][1] >= .8*sum(contagem.values())} for tipo, valores in votos.items()}


def indice_do_cad(caminho, sha, cache=None):
    return cad_search.load(caminho, sha, cache)
