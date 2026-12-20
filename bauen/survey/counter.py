"""Etapa 1, por regras: encontra os candidatos de uma planta.

No PDF, procura cada símbolo da biblioteca pela assinatura dos traços e, onde não há traço, pela
imagem. No DXF, reconhece cada bloco inserido. As etiquetas do projeto (DF-#, AM-#) reforçam os
símbolos e apontam os que ficaram sem desenho reconhecido. Todo achado é só um candidato.
"""
from collections import Counter
import math
import re

import numpy as np

from .. import cad_search, labels, zones
from ..nomenclature_codes import code_for
from ..sheet import Grid, components, open_sheet
from ..signature import CLOSE_SCALES, WIDE_SCALES, Model, _runs, derived
from ..symbol_search import NEAR, search
from ..tasks import portion, progress
from . import contracts, legend, library, names, references

NOME, VERSAO = contracts.REGRA, 'contador-regras-1'
FONTES = {'amostra': 'de Meus símbolos', 'marcacao': 'que você ensinou marcando à mão', 'legenda': 'da legenda', 'referencia': 'das Referências'}
QUASE_TETO = .85                     # Confiança máxima de um quase igual: abaixo da sensibilidade, para o Inspetor conferir.
# Confiança de cada forma de reconhecer um bloco do DXF.
BLOCO = {'classificado': .99, 'legenda': .97, 'etiqueta': .92, 'nome': .90, 'abreviado': .78}


class Candidatos(list):
    """Candidatos com o relatório da contagem: o que foi ignorado, por qual motivo, e avisos."""

    def __init__(self, itens=(), **relatorio):
        super().__init__(itens)
        self.relatorio = {'ignorados': {}, 'avisos': [], 'simbolos': 0, **relatorio}


def contar(planta, biblioteca, opcoes):
    """Candidatos de uma página. ``planta`` traz o arquivo, a leitura da folha e as áreas excluídas."""
    return (_dxf if planta['tipo'] == 'dxf' else _pdf)(planta, biblioteca, opcoes)


def _ignorada(planta, x, y):
    """Região sem contagem onde o ponto está: área excluída, legenda, notas ou carimbo."""
    if zones.inside(planta['areas'], x, y):
        return 'áreas excluídas'
    lida = planta.get('leitura') or {}
    return next((rotulo for nome, rotulo in (('legenda', 'legenda'), ('notas', 'notas'), ('carimbo', 'carimbo'))
                 if zones.inside(lida.get(nome, ()), x, y)), None)


def _candidato(planta, numero, **campos):
    base = dict(id=f"{planta['id']}:{planta['pagina']}:{numero}", planta=planta['id'], pagina=planta['pagina'], pavimento=planta['pavimento'],
                simbolo=None, medidas={}, etiqueta=None, marcacao=None, origem=NOME, versao_do_agente=VERSAO)
    campos['confianca'] = round(float(min(1., max(0., campos['confianca']))), 4)
    return contracts.registro('candidato', **{**base, **campos})


def _pdf(planta, biblioteca, opcoes):
    caminho, sha = planta['arquivo']
    folha = open_sheet(caminho, planta['pagina'], sha)
    alvo, tamanho = (caminho, sha, planta['pagina']), (folha.width, folha.height)
    minimo, regras = opcoes['sensibilidade'], [r for r in biblioteca['regras'] if r.get('active', True)]
    # Com etiquetas cadastradas, vale olhar um pouco abaixo da sensibilidade: a etiqueta certa resgata o símbolo.
    piso = round(max(.65, minimo-labels.MARGIN), 4) if regras else minimo
    simbolos = library.para_planta(biblioteca['simbolos'], planta)
    nomes = {c['id']: c['name'] for c in biblioteca['catalogo']}
    modelos = [Model(open_sheet(s['arquivo'][0], s['pagina'], s['arquivo'][1]), s['caixa']) for s in simbolos]
    # Desenhos característicos primeiro: eles dizem em que tamanho a planta usa os símbolos da legenda.
    # Os simples são procurados nesse tamanho. O que não aparece é procurado de novo em qualquer
    # tamanho e, por fim, em tons parecidos, porque há legendas copiadas de outro arquivo.
    ordem = sorted(range(len(simbolos)), key=lambda k: (not modelos[k].usable or not modelos[k].distinctive, k))
    fila, razoes, sobras, avisos = [(k, 0) for k in ordem], {}, {}, []
    achados, feitas, vezes, quase = {}, 0, {}, {}
    while fila:
        (k, repete), fila = fila[0], fila[1:]
        simbolo, modelo, nome = simbolos[k], modelos[k], nomes.get(simbolos[k]['equipamento'], 'Símbolo')
        origem, escalas = (simbolo['planta'], simbolo['pagina']), WIDE_SCALES if repete else None
        medida = razoes.get(origem, 1.) if simbolo['fonte'] == 'legenda' else 1.
        if not repete and modelo.usable and not modelo.distinctive and not CLOSE_SCALES[0] <= medida <= CLOSE_SCALES[1]:
            escalas = (round(max(WIDE_SCALES[0], medida*.92), 3), round(min(WIDE_SCALES[1], medida*1.08), 3))
        total = feitas+1+len(fila)
        with portion(90*feitas/total, 90*(feitas+1)/total, f'{nome} · '):
            progress(0, 'Procurando na planta…')
            try:
                # Da segunda vez em diante, só dentro da planta: as cópias da legenda não servem de referência.
                encontrados = search((*simbolo['arquivo'], simbolo['pagina']), simbolo['caixa'], alvo, piso, planta['leitura']['util'] if repete else None,
                                     cache=opcoes.get('cache'), scales=escalas, any_tone=repete == 2)
            except ValueError as erro:
                avisos.append(f'{nome}: {erro}')
                encontrados = None
        feitas += 1
        if encontrados is None:
            continue
        if encontrados.report['truncated']:
            avisos.append(f'{nome}: muitos desenhos iguais; a lista foi cortada.')
        onde = [_ignorada(planta, a['x'], a['y']) for a in encontrados]
        achados[k] = [a for a, o in zip(encontrados, onde) if not o]
        # Desenho completo com traço a mais em volta: não é achado, mas vai para o Inspetor conferir.
        quase[k] = [dict(a, quase=True) for a in encontrados.report.get('quase') or () if not _ignorada(planta, a['x'], a['y'])]
        sobras.setdefault(k, Counter(o for o in onde if o))
        vezes[k] = repete
        if simbolo['fonte'] == 'legenda' and modelo.usable:
            if not achados[k] and repete < 2:
                fila.append((k, repete+1))
            elif achados[k] and modelo.distinctive and not repete:
                razoes.setdefault(origem, float(np.median([a['scale'] for a in achados[k]])))
    ignorados = sum(sobras.values(), Counter())
    achados = [(simbolos[k], dict(achado, tentativa=vezes[k])) for k in ordem for achado in [*achados.get(k, ()), *quase.get(k, ())]]
    if not simbolos:
        achados = _das_referencias(planta, folha, nomes, ignorados)
        avisos.append('Sem legenda lida nesta planta e sem amostras no projeto. Ensine um símbolo com "Buscar iguais" e rode de novo.')
    progress(91, 'Conferindo etiquetas…')
    achados = _um_por_lugar(achados, tamanho)
    lugares = _lugares(achados, tamanho)
    numeradas = [p for p in folha.words if '#' in labels.pattern(p['text'])]
    donos = labels.assign(numeradas, [l[:3] for l in lugares], {'text': ''}) if lugares and numeradas else {}
    saida, numero = Candidatos(simbolos=len(simbolos), avisos=list(dict.fromkeys(avisos))), 0
    usadas = {id(palavra) for palavra, _ in donos.values()}
    for k, lugar in enumerate(lugares):
        palavra, distancia = donos.get(k, (None, 0))
        etiqueta = palavra and _etiqueta(palavra, distancia, regras, tamanho)
        achado_de_verdade = any(not a.get('quase') for _, a in lugar[3])
        for simbolo, achado in lugar[3]:
            confere = etiqueta and simbolo['equipamento'] in etiqueta['equipamentos']
            referencia, quase_igual = simbolo['fonte'] == 'referencia', bool(achado.get('quase'))
            if quase_igual and achado_de_verdade:
                continue                       # O lugar já tem um achado: o quase igual não acrescenta nada.
            if achado['score'] < minimo and not confere and not referencia and not quase_igual:
                continue
            fonte = FONTES[simbolo['fonte']]
            if simbolo['fonte'] == 'legenda' and (simbolo['planta'], simbolo['pagina']) != (planta['id'], planta['pagina']):
                fonte = 'da legenda de outra planta'
            numero += 1
            saida.append(_candidato(
                planta, numero, equipamento=simbolo['equipamento'], x=achado['x'], y=achado['y'],
                confianca=min(achado['score'], QUASE_TETO) if quase_igual else achado['score']+(labels.BONUS if confere else 0),
                metodo='vetor' if achado['method'] == 'vector-signature' else 'imagem', simbolo=simbolo['id'], etiqueta=etiqueta,
                medidas={'fonte': simbolo['fonte'], **{n: achado[n] for n in ('angle', 'scale', 'size_pt', 'coverage', 'precision', 'score', 'method', 'engine', 'tentativa', 'quase') if n in achado}},
                motivo=('Desenho parecido com a referência do sistema; a planta não tem legenda lida nem amostra deste símbolo' if referencia
                        else f"Desenho completo do símbolo {fonte}, com traços a mais em volta (outro símbolo encostado ou um símbolo diferente)" if quase_igual
                        else f"Desenho igual ao símbolo {fonte}, semelhança de {achado['score']:.0%}")+(f". A etiqueta {etiqueta['codigo']} confere." if confere else '.')))
    for campos, onde in _so_etiqueta(folha, regras, lugares, usadas, planta, biblioteca):
        if onde:
            ignorados[onde] += 1
        else:
            numero += 1
            saida.append(_candidato(planta, numero, **campos))
    saida.relatorio['ignorados'] = dict(ignorados)
    return saida


def _das_referencias(planta, folha, nomes, ignorados):
    """Último recurso: os desenhos da planta parecidos com as Referências do sistema, sempre com confiança baixa."""
    progress(20, 'Sem legenda nem amostra: comparando com as Referências…')
    achados = []
    for equipamento, x, y, lado, nota in references.procurar(folha):
        x, y = x/folha.width, y/folha.height
        onde = _ignorada(planta, x, y)
        if onde:
            ignorados[onde] += 1
        elif equipamento in nomes:
            achados.append(({'id': 'referencia:'+equipamento, 'fonte': 'referencia', 'equipamento': equipamento, 'planta': planta['id'], 'pagina': planta['pagina']},
                            {'x': round(x, 7), 'y': round(y, 7), 'score': round(references.TETO*nota, 4), 'size_pt': round(lado, 2), 'method': 'reference-image'}))
    return achados


def _um_por_lugar(achados, tamanho):
    """O mesmo equipamento achado por dois desenhos da biblioteca conta uma vez, com a melhor nota."""
    saida = []
    for simbolo, achado in sorted(achados, key=lambda a: (bool(a[1].get('quase')), -a[1]['score'])):
        x, y, raio = achado['x']*tamanho[0], achado['y']*tamanho[1], max(3.5, NEAR*achado['size_pt'])
        if not any(s['equipamento'] == simbolo['equipamento'] and math.hypot(x-a['x']*tamanho[0], y-a['y']*tamanho[1]) < max(raio, NEAR*a['size_pt'])
                   for s, a in saida):
            saida.append((simbolo, achado))
    return saida


def _lugares(achados, tamanho):
    """Junta os achados que ocupam o mesmo lugar: [(x, y, meio lado, [(símbolo, achado)…])], em pontos."""
    lugares = []
    for simbolo, achado in achados:
        x, y, meio = achado['x']*tamanho[0], achado['y']*tamanho[1], achado['size_pt']/2
        lugar = next((l for l in lugares if math.hypot(x-l[0], y-l[1]) < max(3.5, 2*NEAR*max(meio, l[2]))), None)
        if lugar:
            lugar[3].append((simbolo, achado))
        else:
            lugares.append((x, y, meio, [(simbolo, achado)]))
    return lugares


def _etiqueta(palavra, distancia, regras, tamanho):
    regra = code_for(palavra['text'], regras)
    return {'codigo': labels.clean(palavra['text']), 'padrao': labels.pattern(palavra['text']), 'distancia_pt': round(float(distancia), 2),
            'x': round(palavra['x']/tamanho[0], 7), 'y': round(palavra['y']/tamanho[1], 7),
            'equipamentos': list(dict.fromkeys([regra['category_id'], *regra['compatible_categories']])) if regra else []}


def _so_etiqueta(folha, regras, lugares, usadas, planta, biblioteca):
    """Etiquetas cadastradas no projeto que não têm símbolo reconhecido ao lado."""
    if not regras:
        return
    validos = {c['id'] for c in biblioteca['catalogo']}
    run = derived(folha, 'runs', _runs) if len(folha) else np.empty(0)
    curtos = np.flatnonzero((run <= legend.CURTO) & (folha.length <= 1.5*legend.CURTO))
    malha = derived(folha, 'curtos', lambda s: Grid(s.middle[curtos], 16.)) if len(curtos) else None
    largura, altura = folha.width, folha.height
    for palavra in folha.words:
        regra = code_for(palavra['text'], regras)
        if not regra or regra['category_id'] not in validos or id(palavra) in usadas:
            continue
        if any(labels._gap(palavra, x, y, meio) <= labels._reach(palavra) and any(s['equipamento'] == regra['category_id'] for s, _ in quem) for x, y, meio, quem in lugares):
            continue                           # Segunda etiqueta do mesmo aparelho.
        onde = _ignorada(planta, palavra['x']/largura, palavra['y']/altura)
        x, y, lado = palavra['x'], palavra['y'], 0.
        if malha is not None and not onde:     # O desenho solto mais próximo é onde o aparelho deve estar.
            alcance = palavra['w']/2+45
            perto = [(labels._gap(palavra, (q[0]+q[2])/2, (q[1]+q[3])/2, max(q[2]-q[0], q[3]-q[1])/2), q) for q, _ in
                     legend._desenhos(folha, curtos, malha, x-alcance, y-alcance, x+alcance, y+alcance)
                     if 4 <= max(q[2]-q[0], q[3]-q[1]) <= 45 and min(q[2]-q[0], q[3]-q[1]) >= 3]
            perto = [p for p in perto if p[0] <= labels._reach(palavra)]
            if perto:
                q = min(perto, key=lambda p: p[0])[1]
                x, y, lado = (q[0]+q[2])/2, (q[1]+q[3])/2, max(q[2]-q[0], q[3]-q[1])
        codigo = labels.clean(palavra['text'])
        yield dict(equipamento=regra['category_id'], x=round(x/largura, 7), y=round(y/altura, 7), confianca=labels.reading_score(100, False), metodo='texto',
                   medidas={'fonte': 'etiqueta', 'size_pt': round(lado or palavra['h']*2, 2), 'score': labels.reading_score(100, False), 'method': 'text'},
                   etiqueta=_etiqueta(palavra, 0, regras, (largura, altura)),
                   motivo=f'A etiqueta {codigo} está na planta, mas o símbolo ao lado dela não foi reconhecido.'), onde


def _nome_do_bloco(nome):
    return re.sub(r'(?<=[a-z])(?=[A-Z])|[_\-.]+', ' ', nome)


def _dxf(planta, biblioteca, opcoes):
    """Reconhece os blocos inseridos ainda sem equipamento, do sinal mais forte para o mais fraco."""
    progress(10, 'Lendo os blocos do CAD…')
    indice, regras = planta['blocos'], [r for r in biblioteca['regras'] if r.get('active', True)]
    catalogo, conhecidos = biblioteca['catalogo'], biblioteca['blocos']
    validos = {c['id'] for c in catalogo}
    ignorados, saida, sem_nome = Counter(), Candidatos(), Counter()
    alturas = sorted(h for *_, h in indice['texts'] if h > 0)
    unidade = 8/alturas[len(alturas)//2] if alturas else 1.
    palavras = [dict(text=t, x=x*unidade, y=y*unidade, w=w*unidade, h=h*unidade) for t, x, y, w, h in indice['texts']]
    legenda = planta['leitura'] or legenda_do_cad(planta, catalogo)
    da_legenda = {**conhecidos.get('legenda', {}), **legenda['blocos']}
    abertas = [m for m in planta['marcacoes'] if not m['decidida']]
    for vez, marca in enumerate(abertas):
        if vez % 200 == 0:
            progress(10+80*vez/len(abertas), 'Reconhecendo os blocos do CAD…')
        bloco, atributos = indice['blocks'].get(marca['block'], {}), marca['attrs']
        nome = bloco.get('name', marca['block'])
        etiqueta = _etiqueta_do_bloco(marca, indice, palavras, unidade, regras)
        sinal, equipamento = None, marca['category_id']
        if equipamento:                        # Já classificado por uma busca, ainda sem decisão do usuário.
            sinal, confianca, texto = 'busca', float(atributos.get('score') or .9), f'Bloco {nome}, já reconhecido pela busca por bloco.'
        else:
            for tipo, valor, desconto in (('nome', nome, 0), ('desenho', bloco.get('shape'), .04)):
                if conhecidos.get(tipo, {}).get(valor) in validos:
                    sinal, equipamento, confianca = 'classificado', conhecidos[tipo][valor], BLOCO['classificado']-desconto
                    texto = f'Bloco {nome}, o mesmo que você já classificou neste projeto.'
                    break
            if not sinal and nome in da_legenda:
                sinal, (equipamento, descricao) = 'legenda', da_legenda[nome]
                confianca, texto = BLOCO['legenda'], f'Bloco {nome}, que está na legenda como "{descricao}".'
            if not sinal and etiqueta and etiqueta['equipamentos'] and etiqueta['equipamentos'][0] in validos:
                sinal, equipamento, confianca = 'etiqueta', etiqueta['equipamentos'][0], BLOCO['etiqueta']
                texto = f"Bloco {nome} com a etiqueta {etiqueta['codigo']}."
            if not sinal:
                equipamento = names.equipamento(_nome_do_bloco(nome), catalogo)
                if equipamento:
                    inteiro = all(len(p) >= 5 or p in names.PALAVRAS and names.PALAVRAS[p] == '' for p in re.findall(r'[A-Z]+', names.plain(_nome_do_bloco(nome))))
                    sinal, confianca = 'nome', BLOCO['nome' if inteiro else 'abreviado']
                    texto = f'O nome do bloco, {nome}, descreve o equipamento.'
        if not sinal:
            sem_nome[nome] += 1
            continue
        estado = indice['inserts'].get(marca['source_key'], [1, 0])
        onde = ('layers ocultos' if not estado[0] else 'fora da página' if not (0 <= marca['x'] <= 1 and 0 <= marca['y'] <= 1)
                else 'áreas excluídas' if zones.inside(planta['areas'], marca['x'], marca['y'])
                else 'legenda' if marca['source_key'] in legenda['inserts'] else None)
        if onde:
            ignorados[onde] += 1
            continue
        confere = etiqueta and equipamento in etiqueta['equipamentos']
        saida.append(_candidato(
            planta, len(saida)+1, equipamento=equipamento, x=marca['x'], y=marca['y'], confianca=confianca+(labels.BONUS if confere and sinal != 'etiqueta' else 0),
            metodo='bloco-cad', simbolo='bloco:'+nome[:150], etiqueta=etiqueta, marcacao=marca['id'],
            medidas={'fonte': 'bloco', 'sinal': sinal, 'bloco': nome, 'desenho': bloco.get('shape'), 'score': round(confianca, 4), 'method': 'cad-block',
                     'engine': cad_search.ENGINE, 'lado': estado[1]},
            motivo=texto))
    saida.relatorio.update(ignorados=dict(ignorados), simbolos=len({c['simbolo'] for c in saida}),
                           sem_equipamento=[{'bloco': nome, 'quantidade': n} for nome, n in sem_nome.most_common(40)])
    return saida


def _etiqueta_do_bloco(marca, indice, palavras, unidade, regras):
    achada = cad_search._label(marca, indice, palavras, unidade)
    if not achada:
        return None
    regra = code_for(achada['text'], regras)
    return {'codigo': labels.clean(achada['text']), 'padrao': labels.pattern(achada['text']), 'distancia_pt': 0., 'atributo': achada.get('tag'),
            'equipamentos': list(dict.fromkeys([regra['category_id'], *regra['compatible_categories']])) if regra else []}


def legenda_do_cad(planta, catalogo):
    """Legenda desenhada no próprio DXF: blocos empilhados com o nome do equipamento ao lado direito."""
    saida, indice = {'blocos': {}, 'inserts': [], 'itens': []}, planta['blocos']
    # No CAD o eixo y aponta para cima; aqui, como no PDF, para baixo.
    textos = [dict(texto=t, x0=x, y0=-y-h, x1=x+w, y1=-y, h=h) for t, x, y, w, h in indice.get('lines', ())]
    marcas = [m for m in planta['marcacoes'] if '_cad_x' in m['attrs']]
    if not textos or not marcas:
        return saida
    lugar = np.array([(m['attrs']['_cad_x'], -m['attrs']['_cad_y']) for m in marcas], float)
    itens = []
    for t in legend._paragrafos(textos, np.empty((0, 3))):
        if not legend._descritivo(t['texto']):
            continue
        dx = t['x0']-lugar[:, 0]
        perto = np.flatnonzero((dx > 0) & (dx <= 25*t['h']) & (lugar[:, 1] >= t['y0']-1.6*t['h']) & (lugar[:, 1] <= t['y1']+1.6*t['h']))
        if len(perto):                         # Só a coluna de blocos mais próxima do texto.
            perto = perto[dx[perto] <= dx[perto].min()+1.5*t['h']]
            itens += legend._separados(dict(t, simbolos=[(lugar[k, 0], lugar[k, 1]-.3*t['h'], lugar[k, 0], lugar[k, 1]+.3*t['h'], int(k)) for k in perto]))
    if len(itens) < 3:
        return saida
    x, y, h, s = (np.array(v) for v in zip(*((i['x0'], (i['y0']+i['y1'])/2, i['h'], i['simbolos'][0][0]) for i in itens)))
    a, b = np.nonzero((np.abs(x[:, None]-x) <= .6*h[:, None]) & (np.abs(y[:, None]-y) <= 12*h[:, None]) & (np.abs(s[:, None]-s) <= 1.5*h[:, None]))
    rotulo = components(len(itens), a, b)
    for r in np.unique(rotulo):
        grupo = [itens[k] for k in np.flatnonzero(rotulo == r)]
        if len({names.plain(i['texto']) for i in grupo}) < 3 or len({q[4] for i in grupo for q in i['simbolos']}) < 3:
            continue
        for item in grupo:
            equipamento = names.da_legenda(item['texto'], catalogo)
            for *_, k in item['simbolos']:
                nome = indice['blocks'].get(marcas[k]['block'], {}).get('name', marcas[k]['block'])
                saida['inserts'].append(marcas[k]['source_key'])
                saida['itens'].append({'texto': item['texto'][:300], 'bloco': nome, 'equipamento': equipamento})
                if equipamento:
                    saida['blocos'].setdefault(nome, [equipamento, item['texto'][:80]])
    return saida
