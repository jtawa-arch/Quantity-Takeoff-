"""Marcação à mão vira amostra: o desenho em volta do clique entra em Meus símbolos.

Quando o levantamento deixa passar um símbolo (o projetista desenhou diferente da legenda), a pessoa
marca à mão. O desenho daquele ponto passa a ser procurado nos próximos levantamentos do projeto,
sem abrir "Buscar iguais". Só vale quando o desenho se separa sozinho da planta: em volta do clique,
caixas cada vez maiores pegam exatamente os mesmos traços.
"""
import numpy as np

from ..sheet import open_sheet
from ..signature import Model

LADOS = (4., 6., 8., 11., 15., 20., 26., 34.)   # Metade da caixa tentada em volta do clique, em pontos.
PERTO = 2.5                                # O clique pode cair até esta distância fora do desenho.
TAMANHO = (2.5, 40.)                       # Lado de um símbolo, em pontos.
FOLGA = .6                                 # Margem em volta dos traços, como na legenda.
ALONGADO = 1.4                             # Conjunto mais comprido do que isto pode ser dois símbolos encostados.
POR_EQUIPAMENTO = 8                        # Desenhos aprendidos assim, no máximo, por equipamento e projeto.
RAIO = 15.                                 # Clique a até esta distância do símbolo encaixa nele, em pontos.
TENTATIVAS = 4                             # Traços mais perto do clique tentados como símbolo.
ORIGEM = 'marcacao'                        # Valor de symbol_templates.origin das amostras aprendidas.
COR = .20                                  # Croma a partir do qual o traço é colorido, como em signature.Model.
COLORIDA = 30                              # Traços coloridos na página para dizer que os equipamentos são coloridos.
CINZA = ('O desenho neste ponto é cinza, da arquitetura (pilar, parede, porta). Os equipamentos desta '
         'planta são coloridos: clique em cima do símbolo.')


def _coloridos(folha, linhas):
    """Quantos dos traços ``linhas`` são coloridos."""
    cor = folha.palette.max(axis=1)-folha.palette.min(axis=1)
    return int((cor[folha.tone[linhas]] >= COR).sum())


def cinza(folha, quadro):
    """O desenho do quadro é só de traços cinzas numa planta cujos equipamentos são coloridos.

    Um pilar ou uma porta se separam da planta como um símbolo; guardados como amostra, o levantamento
    passaria a contar a arquitetura."""
    if _coloridos(folha, np.arange(len(folha))) < COLORIDA:
        return False                           # Planta toda em preto: a cor não diz nada.
    modelo = Model(folha, quadro)
    return bool(modelo.usable and not _coloridos(folha, modelo.rows))


def _quadro(folha, cx, cy, meio):
    x0, y0 = max(0., cx-meio), max(0., cy-meio)
    x1, y1 = min(folha.width, cx+meio), min(folha.height, cy+meio)
    return {'x': x0/folha.width, 'y': y0/folha.height, 'width': (x1-x0)/folha.width, 'height': (y1-y0)/folha.height}


def _do_clique(folha, linhas, clique):
    """Dois símbolos encostados (avisador em cima do acionador): fica só o que tem o clique.

    Só vale para um conjunto comprido. Corta, no sentido mais comprido, onde nenhum traço atravessa
    e há um vão ou uma linha divisória de lado a lado. Um círculo também tem um lugar onde nenhum
    traço atravessa (os arcos se encontram no meio), mas não tem linha nesse lugar."""
    baixo, alto = folha.low[linhas].astype(float), folha.high[linhas].astype(float)
    lados = alto.max(axis=0)-baixo.min(axis=0)
    eixo = int(lados.argmax())
    if lados[eixo] < ALONGADO*lados[1-eixo]:
        return linhas
    a, b = baixo[:, eixo], alto[:, eixo]
    inicio, fim = a.min(), b.max()
    deitado = (b-a < .4) & (alto[:, 1-eixo]-baixo[:, 1-eixo] >= .6*lados[1-eixo])

    def divide(c):
        if ((a < c-.4) & (b > c+.4)).any():
            return False
        encosta = (a <= c+.4) & (b >= c-.4)
        return not encosta.any() or (deitado & encosta).any()
    cortes = [c for c in sorted(set(a.tolist()) | set(b.tolist())) if inicio+TAMANHO[0] <= c <= fim-TAMANHO[0] and divide(c)]
    de = max([c for c in cortes if c <= clique[eixo]], default=inicio)
    ate = min([c for c in cortes if c >= clique[eixo]], default=fim)
    parte = linhas[(a >= de-.4) & (b <= ate+.4)]
    return parte if len(parte) >= 3 and len(parte) < len(linhas) else linhas


def caixa(folha, x, y):
    """Retângulo do símbolo no ponto (x, y em frações da página), ou None se ele não se separa da planta."""
    cx, cy = x*folha.width, y*folha.height
    antes, inteiro = None, None
    for meio in LADOS:
        modelo = Model(folha, _quadro(folha, cx, cy, meio))
        if not modelo.usable or not (modelo.low[0]-PERTO <= cx <= modelo.high[0]+PERTO and modelo.low[1]-PERTO <= cy <= modelo.high[1]+PERTO):
            antes = None
            continue
        tracos = frozenset(modelo.rows.tolist())
        # A caixa cresceu e nada entrou: o desenho está inteiro. Continua procurando, porque o
        # clique pode ter caído num detalhe de dentro (o círculo pequeno de um acionador).
        if antes == tracos and max(modelo.high-modelo.low) <= TAMANHO[1]:
            inteiro = modelo.rows
        antes = tracos
    if inteiro is None:
        return None
    linhas = _do_clique(folha, inteiro, (cx, cy))
    baixo, alto = folha.low[linhas].min(axis=0).astype(float), folha.high[linhas].max(axis=0).astype(float)
    if not TAMANHO[0] <= max(alto-baixo) <= TAMANHO[1]:
        return None
    x0, y0 = max(0., baixo[0]-FOLGA), max(0., baixo[1]-FOLGA)
    x1, y1 = min(folha.width, alto[0]+FOLGA), min(folha.height, alto[1]+FOLGA)
    return {'x': float(x0/folha.width), 'y': float(y0/folha.height),
            'width': float((x1-x0)/folha.width), 'height': float((y1-y0)/folha.height)}


def perto(folha, x, y):
    """Caixa do símbolo onde a pessoa clicou ou, se o clique caiu do lado, do símbolo mais perto.

    Tenta o ponto do clique e depois os traços mais próximos, até ``RAIO``; os coloridos primeiro,
    porque a arquitetura cinza é fundo. Sem símbolo que se separe da planta, devolve None."""
    clicado = caixa(folha, x, y)
    if not len(folha) or clicado and not cinza(folha, clicado):
        return clicado
    # No clique, nada; ou só arquitetura cinza (um pilar ao lado do acionador): o colorido mais perto vale mais.
    cx, cy = x*folha.width, y*folha.height
    distancia = np.hypot(folha.middle[:, 0]-cx, folha.middle[:, 1]-cy)
    perto = np.flatnonzero(distancia <= RAIO)
    cor = folha.palette.max(axis=1)-folha.palette.min(axis=1)
    coloridos = perto[cor[folha.tone[perto]] >= COR]
    if clicado and not len(coloridos):
        return clicado
    perto = coloridos if len(coloridos) else perto
    tentados = []
    for i in perto[np.argsort(distancia[perto])]:
        px, py = (float(v) for v in folha.middle[i])
        if any(abs(px-a) < 3 and abs(py-b) < 3 for a, b in tentados):
            continue
        tentados.append((px, py))
        quadro = caixa(folha, px/folha.width, py/folha.height)
        if quadro or len(tentados) >= TENTATIVAS:
            return quadro or clicado
    return clicado


def assinatura(folha, quadro):
    """Resumo do desenho, igual em qualquer tamanho: dois desenhos iguais não viram duas amostras."""
    modelo = Model(folha, quadro)
    return modelo.signature['hash'] if modelo.usable else None


def amostra(caminho, sha, pagina, x, y, equipamento, conhecidos):
    """O que guardar para a marcação: {'caixa'}, ou {'motivo'} (e {'outro'}) quando não dá.

    ``conhecidos``: [(caminho, sha, página, caixa, equipamento)] dos desenhos já guardados no projeto.
    O mesmo desenho já guardado para outro equipamento não é guardado de novo: o levantamento
    não saberia qual dos dois contar.
    """
    folha = open_sheet(caminho, pagina, sha)
    quadro = caixa(folha, x, y)
    if not quadro:
        return {'motivo': 'O desenho neste ponto não se separa da planta. Para ensinar, use Buscar iguais.'}
    return conferir(folha, quadro, equipamento, conhecidos)


def conferir(folha, quadro, equipamento, conhecidos):
    """Se o desenho do quadro pode ser guardado: {'caixa'}, ou {'motivo'} (e {'outro'}), como em ``amostra``."""
    if cinza(folha, quadro):
        return {'motivo': CINZA}
    minha = assinatura(folha, quadro)
    if not minha:
        return {'motivo': 'O desenho neste ponto é simples demais para ser procurado.'}
    for outro_caminho, outro_sha, outra_pagina, outra_caixa, outro in sorted(conhecidos, key=lambda c: c[4] != equipamento):
        try:
            if assinatura(open_sheet(outro_caminho, outra_pagina, outro_sha), outra_caixa) != minha:
                continue
        except (OSError, ValueError, RuntimeError):
            continue                           # Planta antiga que não abre não impede aprender.
        if outro == equipamento:
            return {'motivo': 'Este desenho já é procurado para este equipamento.'}
        return {'motivo': 'Este desenho já está guardado para outro equipamento.', 'outro': outro}
    return {'caixa': quadro}
