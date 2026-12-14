"""Leitura do que está na folha e não é planta: legenda, notas e carimbo.

Cada linha da legenda com um símbolo à esquerda do texto vira uma amostra do que o texto
descreve. Nada é contado dentro da legenda, das notas e do carimbo.
"""
import re

import numpy as np

from ..floors import plain
from ..sheet import Grid, components
from ..signature import _runs, derived

CURTO = 60.                    # Traço que pertence a uma reta maior do que isto é tabela, parede ou cabo.
ALCANCE = 110.                 # Distância máxima entre o texto e o símbolo dele, em pontos.
LADO = (3., 70.)               # Tamanho de um símbolo.
ALINHADO = 5.                  # Os símbolos de uma legenda ficam um embaixo do outro, com esta folga.
TITULO = re.compile(r'(?:LEGENDAS?|SIMBOLOGIAS?|SIMBOLOS?|CONVENCOES)\b.{0,60}')
NOTAS = re.compile(r'(?:NOTAS?|OBSERVACOES|OBSERVACAO|OBS)\b.{0,25}')
CARIMBO = re.compile(r'(ESCALA|REVISAO|REV|FOLHA|PRANCHA|DESENHO|DESENHISTA|PROJETISTA|PROJETO|RESPONSAVEL|CREA|CAU|ART|RRT|PROPRIETARIO|CLIENTE'
                     r'|OBRA|ENDERECO|LOCAL|DATA|APROVACAO|APROVADO|VERIFICACAO|VERIFICADO|CONTEUDO|TITULO|ETAPA|FASE|ARQUIVO|DISCIPLINA|EMISSAO'
                     r'|MODIFICACOES|REFERENCIA|FORMATO|COORDENACAO|AUTOR|ASSINATURA|OCUPACAO)\b')
ESCALA = re.compile(r'\b1 ?[:/] ?(\d{1,4})\b')


def linhas(sheet):
    """Linhas de texto horizontais da folha: texto e quadro de cada uma, de cima para baixo."""
    return derived(sheet, 'linhas', lambda s: _linhas(s.words))


def _linhas(words):
    grupos = {}
    for indice, word in enumerate(words):
        # Texto na vertical não é linha de legenda; em siglas curtas não dá para saber pelo formato.
        if word['w'] >= .9*word['h'] or len(word['text']) <= 2:
            grupos.setdefault(word.get('line') or (indice,), []).append(word)
    partes = []
    for grupo in grupos.values():
        grupo.sort(key=lambda w: w['x'])
        atual = []
        for word in grupo:
            # Colunas vizinhas às vezes chegam na mesma linha do PDF.
            if atual and (word['x']-word['w']/2-atual[-1]['x']-atual[-1]['w']/2 > 2.5*max(word['h'], atual[-1]['h'])
                          or abs(word['y']-atual[-1]['y']) > .6*word['h']):
                partes.append(atual)
                atual = []
            atual.append(word)
        partes.append(atual)
    if not partes:
        return []
    quadro = np.array([[min(w['x']-w['w']/2 for w in p), min(w['y']-w['h']/2 for w in p),
                        max(w['x']+w['w']/2 for w in p), max(w['y']+w['h']/2 for w in p)] for p in partes])
    alto, meio = quadro[:, 3]-quadro[:, 1], (quadro[:, 1]+quadro[:, 3])/2
    # Textos gravados palavra por palavra: emenda o que continua na mesma altura.
    esquerda, direita = np.stack([quadro[:, 0], meio], 1), np.stack([quadro[:, 2], meio], 1)
    i, j = Grid(esquerda, 12.).pairs(direita, np.maximum(1., .9*alto))
    junto = (i != j) & (np.abs(meio[i]-meio[j]) <= .3*alto[i]) & (np.abs(np.log(alto[i]/alto[j])) < .3) & (esquerda[j, 0] >= direita[i, 0]-.3*alto[i])
    rotulo = components(len(partes), i[junto], j[junto])
    saida = []
    for r in np.unique(rotulo):
        membros = np.flatnonzero(rotulo == r)
        palavras = sorted((w for m in membros for w in partes[m]), key=lambda w: w['x'])
        x0, y0 = quadro[membros, :2].min(axis=0)
        x1, y1 = quadro[membros, 2:].max(axis=0)
        saida.append({'texto': ' '.join(w['text'] for w in palavras), 'x0': float(x0), 'y0': float(y0), 'x1': float(x1), 'y1': float(y1),
                      'h': float(np.median(alto[membros]))})
    return sorted(saida, key=lambda t: (t['y0'], t['x0']))


def _longas(sheet):
    """Retas longas na horizontal e na vertical, com os pedaços emendados: (posição, início, fim)."""
    run = derived(sheet, 'runs', _runs)
    inicio, fim = sheet.points[:, 0].astype(float), sheet.points[:, 8].astype(float)
    passo = np.abs(fim-inicio)
    saida = []
    for eixo in (0, 1):
        pega = np.flatnonzero(~sheet.kind & (run > CURTO) & (passo[:, 1-eixo] < .5) & (passo[:, eixo] > .5))
        onde = (inicio[pega, 1-eixo]+fim[pega, 1-eixo])/2
        a, b = np.minimum(inicio[pega, eixo], fim[pega, eixo]), np.maximum(inicio[pega, eixo], fim[pega, eixo])
        retas = []
        for k in np.lexsort((a, np.round(onde, 0))):
            if retas and abs(retas[-1][0]-onde[k]) < .8 and a[k] <= retas[-1][2]+1:
                retas[-1][2] = max(retas[-1][2], b[k])
            else:
                retas.append([onde[k], a[k], b[k]])
        saida.append(np.array([r for r in retas if r[2]-r[1] > CURTO], float).reshape(-1, 3))
    return saida


def _paragrafos(textos, horizontais):
    """Junta as linhas seguidas do mesmo texto: mesmo começo, mesma letra, sem reta entre elas."""
    if not textos:
        return []
    q = np.array([[t['x0'], t['y0'], t['x1'], t['y1'], t['h']] for t in textos])
    meio = (q[:, 1]+q[:, 3])/2
    i, j = Grid(np.stack([q[:, 0], meio], 1), 12.).pairs(np.stack([q[:, 0], meio+1.35*q[:, 4]], 1), .65*q[:, 4])
    passo = meio[j]-meio[i]
    serve = (passo > .8*q[i, 4]) & (np.abs(q[i, 0]-q[j, 0]) <= np.maximum(1.5, .5*q[i, 4])) & (np.abs(np.log(q[i, 4]/q[j, 4])) < .28)
    i, j, passo = i[serve], j[serve], passo[serve]
    ordem = np.lexsort((passo, i))
    i, j = i[ordem], j[ordem]
    primeiro = np.r_[True, i[1:] != i[:-1]] if len(i) else np.zeros(0, bool)
    liga = [(a, b) for a, b in zip(i[primeiro], j[primeiro])
            if not _entre(horizontais, meio[a], meio[b], q[a, 0])]
    rotulo = components(len(textos), *np.array(liga, np.int64).reshape(-1, 2).T)
    grupos = {}
    for k, r in enumerate(rotulo):
        grupos.setdefault(r, []).append(textos[k])
    return [_paragrafo(g) for g in grupos.values()]


def _paragrafo(grupo):
    return {'texto': ' '.join(t['texto'] for t in grupo), 'linhas': grupo, 'x0': min(t['x0'] for t in grupo), 'y0': min(t['y0'] for t in grupo),
            'x1': max(t['x1'] for t in grupo), 'y1': max(t['y1'] for t in grupo), 'h': grupo[0]['h']}


def _entre(retas, de, ate, onde):
    return len(retas) and bool(((retas[:, 0] > de) & (retas[:, 0] < ate) & (retas[:, 1] <= onde+2) & (retas[:, 2] >= onde+8)).any())


def _faixa(texto, horizontais, vizinhos):
    """Altura da linha da legenda: entre as retas da tabela ou a meio caminho dos textos vizinhos."""
    centro, x0 = (texto['y0']+texto['y1'])/2, texto['x0']
    if len(horizontais):
        retas = horizontais[(horizontais[:, 1] <= x0+2) & (horizontais[:, 2] >= x0+8), 0]
        acima, abaixo = retas[retas < centro], retas[retas > centro]
        if len(acima) and len(abaixo) and abaixo.min()-acima.max() <= 90:
            return float(acima.max()), float(abaixo.min())
    limite = max(25., 2.5*texto['h'], .8*(texto['y1']-texto['y0']))
    topo = max([(v['y1']+texto['y0'])/2 for v in vizinhos if v['y1'] <= centro]+[centro-limite])
    fundo = min([(v['y0']+texto['y1'])/2 for v in vizinhos if v['y0'] >= centro]+[centro+limite])
    return topo, fundo


def _desenhos(sheet, curtos, malha, x0, y0, x1, y1):
    """Desenhos separados dentro do quadro: [(quadro, traços)], da esquerda para a direita."""
    centro, meio = np.array([[(x0+x1)/2, (y0+y1)/2]]), max(x1-x0, y1-y0)/2
    _, achados = malha.pairs(centro, meio)
    tracos = curtos[achados]
    tracos = tracos[(sheet.low[tracos, 0] >= x0) & (sheet.high[tracos, 0] <= x1) & (sheet.low[tracos, 1] >= y0-.5) & (sheet.high[tracos, 1] <= y1+.5)]
    if not len(tracos) or len(tracos) > 900:
        return []
    pontos = sheet.points[tracos].reshape(-1, 2).astype(float)
    dono = np.repeat(np.arange(len(tracos)), 9)
    a, b = Grid(pontos, 2.).pairs(pontos, 1.5)
    rotulo = components(len(tracos), dono[a], dono[b])
    grupos = [tracos[rotulo == r] for r in np.unique(rotulo)]
    if len(grupos) > 60:                       # Desenho da planta, e não um símbolo de legenda.
        return []
    quadros = [np.r_[sheet.low[g].min(axis=0), sheet.high[g].max(axis=0)].astype(float) for g in grupos]
    # Peças soltas do mesmo símbolo (os traços em volta de um avisador) ficam a uma fração do tamanho dele.
    juntou = True
    while juntou and len(grupos) > 1:
        juntou = False
        for m in range(len(grupos)):
            for n in range(m+1, len(grupos)):
                p, r = quadros[m], quadros[n]
                folga = max(p[0]-r[2], r[0]-p[2], p[1]-r[3], r[1]-p[3])
                maior = max(p[2]-p[0], p[3]-p[1], r[2]-r[0], r[3]-r[1])
                if folga <= min(4.5, max(1.5, .25*maior)):
                    grupos[m] = np.concatenate([grupos[m], grupos.pop(n)])
                    quadros[m] = np.r_[np.minimum(p[:2], r[:2]), np.maximum(p[2:], r[2:])]
                    quadros.pop(n)
                    juntou = True
                    break
            if juntou:
                break
    return sorted(zip([tuple(float(v) for v in q) for q in quadros], grupos), key=lambda p: p[0][0])


def _moldura(sheet, desenhos):
    """Tira a célula da tabela desenhada como retângulo curto em volta de cada símbolo.

    Só é célula quando o retângulo se repete, do mesmo tamanho, encostado no da linha seguinte.
    """
    caixas = {}
    for d in desenhos:
        x0, y0, x1, y1 = d['quadro']
        g = d['tracos']
        dx, dy = (sheet.high[g]-sheet.low[g]).T
        borda = ((dy < .3) & (dx >= .95*(x1-x0)) & ((np.abs(sheet.low[g, 1]-y0) < .4) | (np.abs(sheet.high[g, 1]-y1) < .4))
                 | (dx < .3) & (dy >= .95*(y1-y0)) & ((np.abs(sheet.low[g, 0]-x0) < .4) | (np.abs(sheet.high[g, 0]-x1) < .4)))
        d['borda'] = borda
        if borda.sum() >= 4 and (~borda).any():
            caixas.setdefault((round(x0), round(x1-x0), round(y1-y0)), []).append(d)
    for iguais in caixas.values():
        iguais.sort(key=lambda d: d['quadro'][1])
        encostados = sum(abs(b['quadro'][1]-a['quadro'][3]) <= .07*(a['quadro'][3]-a['quadro'][1]) for a, b in zip(iguais, iguais[1:]))
        if len(iguais) >= 3 and encostados >= .6*(len(iguais)-1):
            for d in iguais:
                d['tracos'] = d['tracos'][~d['borda']]
                g = d['tracos']
                d['quadro'] = (*(float(v) for v in sheet.low[g].min(axis=0)), *(float(v) for v in sheet.high[g].max(axis=0)))


def _empilhados(textos, titulos):
    """Textos que podem ser itens de legenda: pelo menos três alinhados e próximos, ou abaixo de um título."""
    serve = [t for t in textos if sum(c.isalpha() for c in t['texto']) >= 4]
    if not serve:
        return []
    lugar = np.array([(t['x0'], (t['y0']+t['y1'])/2) for t in serve])
    a, b = Grid(lugar*(10, 1), 100.).pairs(lugar*(10, 1), 95.)
    perto = np.abs(lugar[a, 0]-lugar[b, 0]) <= 4
    rotulo = components(len(serve), a[perto], b[perto])
    nomes = {}
    for t, r in zip(serve, rotulo):
        nomes.setdefault(r, set()).add(plain(t['texto']))
    return [t for t, r in zip(serve, rotulo) if len(nomes[r]) >= 3
            or any(0 <= t['y0']-q['y0'] <= 300 and abs(t['x0']-q['x0']) <= 300 for q in titulos)]


def _itens(sheet, textos, titulos, horizontais, verticais):
    """Textos que têm um símbolo logo à esquerda, com o quadro de cada símbolo."""
    run = derived(sheet, 'runs', _runs)
    curtos = np.flatnonzero((run <= CURTO) & (sheet.length <= 1.5*CURTO))
    malha = derived(sheet, 'curtos', lambda s: Grid(s.middle[curtos], 16.))
    descreve = _empilhados(textos, titulos)
    if not descreve or not len(curtos):
        return []
    q = np.array([[t['x0'], t['y0'], t['x1'], t['y1']] for t in textos])
    grande = np.array([len(t['texto']) >= 8 and t['x1']-t['x0'] >= 30 for t in textos])
    saida = []
    for t in descreve:
        coluna = [textos[k] for k in np.flatnonzero((np.abs(q[:, 0]-t['x0']) <= 4) & (q[:, 1] < t['y1']+60) & (q[:, 3] > t['y0']-60)) if textos[k] is not t]
        y0, y1 = _faixa(t, horizontais, coluna)
        centro = (t['y0']+t['y1'])/2
        # O símbolo vem antes de outro texto à esquerda e, na tabela, na primeira célula com desenho.
        lado = grande & (q[:, 2] <= t['x0']) & (q[:, 3] > y0+1) & (q[:, 1] < y1-1)
        fim = max([t['x0']-ALCANCE, 0.]+list(q[lado, 2]+1))
        cortes = [t['x0']-.5]
        if len(verticais):
            passa = (verticais[:, 1] <= centro) & (verticais[:, 2] >= centro) & (verticais[:, 0] < t['x0']-.5) & (verticais[:, 0] > fim)
            cortes += sorted(verticais[passa, 0], reverse=True)
        achados = []
        for direita, esquerda in zip(cortes, [*cortes[1:], fim]):
            if direita-esquerda > LADO[0]:
                achados = _desenhos(sheet, curtos, malha, esquerda+.3, y0+.3, direita-.3, y1-.3)
                if achados:
                    break
        saida += [{'texto': t, 'quadro': quadro, 'tracos': tracos} for quadro, tracos in achados]
    _moldura(sheet, saida)
    # Um desenho é símbolo de um texto só: o que está na altura dele.
    dono, itens = {}, {}
    for d in sorted(saida, key=lambda d: abs(d['quadro'][1]+d['quadro'][3]-d['texto']['y0']-d['texto']['y1'])):
        dono.setdefault(int(d['tracos'].min()), d['texto'])
    for d in saida:
        if dono[int(d['tracos'].min())] is not d['texto']:
            continue
        x0, y0, x1, y1 = d['quadro']
        if LADO[0] <= max(x1-x0, y1-y0) <= LADO[1] and min(x1-x0, y1-y0) >= 1.5 and sheet.length[d['tracos']].sum() >= 6:
            itens.setdefault(id(d['texto']), dict(d['texto'], simbolos=[]))['simbolos'].append(d['quadro'])
    return list(itens.values())


def _separados(item):
    """Um parágrafo com vários símbolos empilhados são várias linhas da legenda, uma por símbolo."""
    if len(item['linhas']) < 2 or len(item['simbolos']) < 2:
        return [item]
    grupos = []
    for s in sorted(item['simbolos'], key=lambda s: (s[1]+s[3])/2):
        if grupos and s[1] < grupos[-1][0][3]:
            grupos[-1].append(s)
        else:
            grupos.append([s])
    if len(grupos) < 2:
        return [item]
    centros = [sum(s[1]+s[3] for s in g)/2/len(g) for g in grupos]
    donos = {}
    for linha in item['linhas']:
        perto = min(range(len(grupos)), key=lambda k: abs(centros[k]-(linha['y0']+linha['y1'])/2))
        donos.setdefault(perto, []).append(linha)
    return [dict(_paragrafo(donos[k]), simbolos=grupos[k]) for k in sorted(donos)]


def _descritivo(texto):
    """Nome de um item, e não um código de planta (DF-01, SALA 3)."""
    return sum(c.isalpha() for c in texto) >= 7 and len(re.findall(r'[^\W\d_]{3,}', texto)) >= 1


def _eixo(item):
    return (min(s[0] for s in item['simbolos'])+max(s[2] for s in item['simbolos']))/2


def _colunas(sheet, itens, titulos, horizontais):
    """Colunas de itens alinhados que formam uma legenda, com a região de cada uma.

    Textos da planta também podem ter desenhos à esquerda. Na legenda, os símbolos ficam no mesmo
    eixo, os nomes são diferentes e quase não há outro desenho em volta.
    """
    if not itens:
        return []
    x = np.array([i['x0'] for i in itens])
    y = np.array([(i['y0']+i['y1'])/2 for i in itens])
    s = np.array([_eixo(i) for i in itens])
    a, b = np.nonzero((np.abs(x[:, None]-x) <= 8) & (np.abs(y[:, None]-y) <= 95) & (np.abs(s[:, None]-s) <= ALINHADO))
    rotulo, saida = components(len(itens), a, b), []
    for r in np.unique(rotulo):
        grupo = sorted((itens[k] for k in np.flatnonzero(rotulo == r)), key=lambda i: i['y0'])
        eixo = float(np.median([_eixo(i) for i in grupo]))
        grupo = [i for i in grupo if abs(_eixo(i)-eixo) <= ALINHADO]
        nomes = {plain(i['texto']) for i in grupo if _descritivo(i['texto'])}
        if not nomes:
            continue
        esquerda, topo = min(q[0] for i in grupo for q in i['simbolos']), min(i['y0'] for i in grupo)
        direita = max(i['x1'] for i in grupo)
        titulo = any(t['y1'] <= topo+6 and topo-t['y1'] <= 130 and t['x0'] < direita+120 and t['x1'] > esquerda-120 for t in titulos)
        if not titulo and len(nomes) < 3:
            continue
        quadro = _quadro_da_coluna(grupo, horizontais)
        if _tinta_propria(sheet, grupo, quadro) >= (.35 if titulo else .6):
            saida.append((grupo, quadro))
    return saida


def _tinta_propria(sheet, grupo, quadro):
    """Parte do desenho da região que é dos próprios símbolos. Na planta, quase tudo é outra coisa."""
    run = derived(sheet, 'runs', _runs)
    dentro = ((sheet.low >= quadro[:2]).all(axis=1) & (sheet.high <= quadro[2:]).all(axis=1) & (run <= CURTO) & (sheet.length <= 1.5*CURTO))
    meu = np.zeros(len(sheet), bool)
    for item in grupo:
        for s in item['simbolos']:
            meu |= (sheet.low >= np.array(s[:2])-.5).all(axis=1) & (sheet.high <= np.array(s[2:])+.5).all(axis=1)
    return float(sheet.length[dentro & meu].sum()/max(sheet.length[dentro].sum(), 1e-9))


def _cobre(quadros, folga=0.):
    q = np.array(quadros, float)
    return (float(q[:, 0].min()-folga), float(q[:, 1].min()-folga), float(q[:, 2].max()+folga), float(q[:, 3].max()+folga))


def _quadro_da_coluna(grupo, horizontais):
    quadro = _cobre([(i['x0'], i['y0'], i['x1'], i['y1']) for i in grupo]+[s for i in grupo for s in i['simbolos']])
    if len(horizontais):                       # Numa tabela, a região vai até as retas dela.
        dentro = horizontais[(horizontais[:, 0] >= quadro[1]-30) & (horizontais[:, 0] <= quadro[3]+30)
                             & (horizontais[:, 1] <= quadro[0]+4) & (horizontais[:, 2] >= grupo[0]['x0']+8) & (horizontais[:, 2]-horizontais[:, 1] <= 900)]
        if len(dentro) >= 3:
            quadro = _cobre([quadro, (dentro[:, 1].min(), dentro[:, 0].min(), dentro[:, 2].max(), dentro[:, 0].max())])
    return _cobre([quadro], 4.)


def _unir(quadros, horizontal, vertical):
    """Junta regiões vizinhas lado a lado ou uma embaixo da outra."""
    quadros = list(quadros)
    juntou = True
    while juntou:
        juntou = False
        for m in range(len(quadros)):
            for n in range(m+1, len(quadros)):
                a, b = quadros[m], quadros[n]
                dx, dy = max(a[0], b[0])-min(a[2], b[2]), max(a[1], b[1])-min(a[3], b[3])
                largura, altura = min(a[2]-a[0], b[2]-b[0]), min(a[3]-a[1], b[3]-b[1])
                if dx <= horizontal and dy <= -.3*altura or dy <= vertical and dx <= -.5*largura:
                    quadros[m] = _cobre([a, b])
                    quadros.pop(n)
                    juntou = True
                    break
            if juntou:
                break
    return quadros


def _notas(textos):
    """Blocos de notas: do título até onde o texto corrido termina."""
    saida = []
    for titulo in textos:
        if not NOTAS.fullmatch(plain(titulo['texto'])):
            continue
        quadro = [titulo[k] for k in ('x0', 'y0', 'x1', 'y1')]
        for t in textos:                       # Já vêm de cima para baixo.
            if t is titulo or t['y0'] < titulo['y0'] or TITULO.fullmatch(plain(t['texto'])):
                continue
            if t['y0']-quadro[3] <= 3.4*t['h'] and t['x0'] <= quadro[2]+40 and t['x1'] >= quadro[0]-40:
                quadro = list(_cobre([quadro, (t['x0'], t['y0'], t['x1'], t['y1'])]))
        if quadro[3] > titulo['y1']:
            saida.append(_cobre([quadro], 4.))
    return _unir(saida, 10, 10)


def _carimbo(textos, horizontais, largura, altura):
    """Região do carimbo: onde se juntam os campos dele (escala, folha, responsável…)."""
    campos = []
    for t in textos:
        nome = CARIMBO.match(plain(t['texto']))
        # "ESCALA 1:75" sozinha costuma ser o título de um desenho, não o carimbo.
        if nome and (len(t['texto'].split()) <= 3 or ':' in t['texto'][:nome.end()+2]) and not ESCALA.search(t['texto']):
            campos.append((nome.group(1), t))
    if len(campos) < 4:
        return None
    centro = np.array([((t['x0']+t['x1'])/2, (t['y0']+t['y1'])/2) for _, t in campos])
    raio = max(150., .08*max(largura, altura))
    a, b = np.nonzero(np.hypot(*(centro[:, None]-centro[None]).transpose(2, 0, 1)) <= raio)
    rotulo = components(len(campos), a, b)
    melhor = max(np.unique(rotulo), key=lambda r: len({campos[k][0] for k in np.flatnonzero(rotulo == r)}))
    grupo = [campos[k] for k in np.flatnonzero(rotulo == melhor)]
    if len({nome for nome, _ in grupo}) < 4:
        return None
    x0, y0, x1, y1 = _cobre([(t['x0'], t['y0'], t['x1'], t['y1']) for _, t in grupo], 12.)
    if x1 < .5*largura and y1 < .5*altura:     # Campos espalhados na planta: carimbo fica na borda direita ou embaixo.
        return None
    if len(horizontais):                       # As retas do quadro do carimbo dizem até onde ele vai.
        dele = horizontais[(horizontais[:, 0] >= y0) & (horizontais[:, 0] <= y1) & (horizontais[:, 2]-horizontais[:, 1] <= .6*largura)
                           & (np.minimum(horizontais[:, 2], x1)-np.maximum(horizontais[:, 1], x0) >= .5*(x1-x0))]
        if len(dele):
            x0, x1 = min(x0, float(dele[:, 1].min())), max(x1, float(dele[:, 2].max()))
    return (x0, y0, largura if x1 > .9*largura-60 else x1, altura if y1 > .9*altura-60 else y1)


def _util(largura, altura, regioes, verticais, horizontais):
    """Parte da folha ocupada pela planta: sem a margem e sem a coluna ou a faixa do carimbo."""
    x0, y0, x1, y1 = .008*largura, .008*altura, .992*largura, .992*altura
    coluna = [r for r in regioes if r[0] > .55*largura and r[2] > .8*largura]
    if coluna and sum(r[3]-r[1] for r in coluna) > .25*altura:
        corte = min(r[0] for r in coluna)
        if len(verticais):
            retas = verticais[(verticais[:, 2]-verticais[:, 1] > .5*altura) & (verticais[:, 0] > corte-90) & (verticais[:, 0] <= corte+6), 0]
            corte = float(retas.max()) if len(retas) else corte
        x1 = min(x1, corte)
    faixa = [r for r in regioes if r[1] > .6*altura and r[3] > .85*altura and r not in coluna]
    if faixa and sum(r[2]-r[0] for r in faixa) > .5*largura:
        corte = min(r[1] for r in faixa)
        if len(horizontais):
            retas = horizontais[(horizontais[:, 2]-horizontais[:, 1] > .5*largura) & (horizontais[:, 0] > corte-90) & (horizontais[:, 0] <= corte+6), 0]
            corte = float(retas.max()) if len(retas) else corte
        y1 = min(y1, corte)
    return x0, y0, x1, y1


def _escala(textos):
    """Denominador da escala da planta (75 em 1:75), ou None. Vale a mais citada."""
    votos = {}
    for t in textos:
        for numero in ESCALA.findall(t['texto']):
            if 10 <= int(numero) <= 1000:
                votos[int(numero)] = votos.get(int(numero), 0)+(3 if 'ESC' in plain(t['texto']) else 1)
    return max(votos, key=votos.get) if votos else None


def ler(sheet):
    """Leitura completa da folha, guardada junto com ela.

    ``itens``: linhas da legenda (texto e quadros dos símbolos); ``legenda``, ``notas`` e ``carimbo``:
    regiões sem contagem; ``util``: quadro da planta; ``escala``. Tudo em pontos da página.
    """
    return derived(sheet, 'leitura', _ler)


def _ler(sheet):
    textos = linhas(sheet)
    horizontais, verticais = _longas(sheet) if len(sheet) else (np.empty((0, 3)), np.empty((0, 3)))
    carimbo = _carimbo(textos, horizontais, sheet.width, sheet.height)

    def fora_do_carimbo(t):
        return carimbo is None or not (carimbo[0] <= t['x0'] <= carimbo[2] and carimbo[1] <= t['y0'] <= carimbo[3])
    titulos = [t for t in textos if TITULO.fullmatch(plain(t['texto']))]
    paragrafos = _paragrafos([t for t in textos if fora_do_carimbo(t)], horizontais)
    itens = [parte for item in _itens(sheet, paragrafos, titulos, horizontais, verticais) for parte in _separados(item)] if len(sheet) else []
    colunas = _colunas(sheet, itens, titulos, horizontais)
    legenda = _unir([quadro for _, quadro in colunas], 60, 70)
    notas = _notas(textos)
    regioes = [*legenda, *notas, *([carimbo] if carimbo else [])]
    return {'itens': [i for grupo, _ in colunas for i in grupo], 'legenda': legenda, 'notas': notas, 'carimbo': [carimbo] if carimbo else [],
            'util': _util(sheet.width, sheet.height, regioes, verticais, horizontais), 'escala': _escala(textos)}
