"""As "Referências" do sistema como último recurso, em prancha sem legenda e sem nenhuma amostra.

São imagens pequenas da legenda de um projeto antigo, guardadas no banco (tabela reference_symbols).
Cada desenho solto da planta é comparado com elas, sem giro e no mesmo tamanho. É só uma pista: a
confiança fica baixa e tudo vai para revisão.
"""
from functools import lru_cache
import sqlite3

import cv2
import numpy as np

from .. import db as banco
from ..sheet import Grid
from ..signature import _runs, derived
from . import legend

BANCO = None                                   # Caminho do banco; sem ele, as imagens que vêm com o programa.
LADO, MINIMO, TETO = 44, .92, .70              # Quadro em pontos de imagem, semelhança mínima e confiança máxima.
TAMANHO = (6., 45.)                            # Maior lado de um símbolo na planta, em pontos.
MAXIMO = 40                                    # Por equipamento: acima disso o desenho é de outra coisa.
# Equipamentos que só se distinguem pelas letras de dentro; os módulos dividem o mesmo desenho.
# O Módulo de comando vale para o de sirenes (MC) e para o relé (MR), que têm a mesma função.
LETRAS = {'SDAI-004': ('AV',), 'SDAI-006': ('PS',), 'SDAI-008': ('MC', 'MR'), 'SDAI-010': ('MM',)}
MESMO_DESENHO = {'SDAI-010': 'SDAI-008'}


def usar(caminho):
    """As Referências passam a vir deste banco."""
    global BANCO
    BANCO = str(caminho)
    _biblioteca.cache_clear()


def _lista():
    """[(equipamento, disciplina, PNG)] das Referências: do banco ou, sem ele, das que vêm com o programa."""
    if BANCO:
        try:
            db = sqlite3.connect(f'file:{BANCO}?mode=ro', uri=True)
            try:
                linhas = db.execute('SELECT id,discipline,png FROM reference_symbols ORDER BY id').fetchall()
            finally:
                db.close()
            if linhas:
                return linhas
        except sqlite3.Error:
            pass
    return [(e['id'], e['discipline'], (banco.REFERENCIAS/e['image']).read_bytes())
            for e in banco.reference_symbols() if (banco.REFERENCIAS/e['image']).is_file()]


def imagem(equipamento):
    """PNG da referência de um equipamento, ou None."""
    return next((png for id, _, png in _lista() if id == equipamento), None)


def _quadro(tinta):
    """(tinta, distância de cada ponto até ela)."""
    return tinta, cv2.distanceTransform(np.where(tinta, 0, 255).astype(np.uint8), cv2.DIST_L2, 5)


def _tinta(equipamento):
    """Traços vermelhos da imagem, sem as letras, ajustados ao quadro; e a proporção do desenho."""
    cor = cv2.imdecode(np.frombuffer(imagem(equipamento), np.uint8), cv2.IMREAD_COLOR).astype(int)
    tinta = ((cor[..., 2] > 120) & (cor[..., 2]-np.maximum(cor[..., 0], cor[..., 1]) > 50)).astype(np.uint8)
    if equipamento in LETRAS:                  # Só o contorno: as letras são conferidas pelo texto da planta.
        _, rotulo, medidas, _ = cv2.connectedComponentsWithStats(tinta, connectivity=8)
        tinta = (rotulo == 1+int(np.argmax(medidas[1:, 2]*medidas[1:, 3]))).astype(np.uint8)
    linhas, colunas = np.nonzero(tinta)
    recorte = tinta[linhas.min():linhas.max()+1, colunas.min():colunas.max()+1]*255
    if equipamento in MESMO_DESENHO.values():  # No módulo, uma das letras encosta no quadrado.
        a, l = recorte.shape
        recorte[int(.23*a):int(.77*a), int(.23*l):int(.77*l)] = 0
    escala = .9*LADO/max(recorte.shape)
    menor = cv2.resize(recorte, (max(1, round(recorte.shape[1]*escala)), max(1, round(recorte.shape[0]*escala))), interpolation=cv2.INTER_AREA if escala < 1 else cv2.INTER_LINEAR)
    quadro = np.zeros((LADO, LADO), bool)
    y, x = (LADO-menor.shape[0])//2, (LADO-menor.shape[1])//2
    quadro[y:y+menor.shape[0], x:x+menor.shape[1]] = menor > 110
    return quadro, recorte.shape[1]/recorte.shape[0]


@lru_cache(maxsize=1)
def _biblioteca():
    """[(equipamento, letras, [(proporção, quadro)…])]: os quatro giros, com a área cheia e só com o contorno dela."""
    saida = []
    for id, disciplina, _ in _lista():
        if disciplina != 'SDAI':
            continue
        try:
            tinta, proporcao = _tinta(MESMO_DESENHO.get(id, id))
        except (TypeError, ValueError, cv2.error):
            continue                           # Imagem ausente ou sem desenho.
        cheio = cv2.erode(tinta.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
        formas = [tinta]+([tinta & ~(cv2.erode(tinta.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0)] if cheio.any() else [])
        saida.append((id, LETRAS.get(id),
                      [(1/proporcao if giro % 2 else proporcao, _quadro(np.rot90(forma, giro).copy())) for forma in formas for giro in range(4)]))
    return saida


def _soltos(folha, curtos):
    """Quadros dos desenhos pequenos da planta que não encostam em outros: [x0, y0, x1, y1], em pontos."""
    escala = min(3., 9000/max(folha.width, folha.height))
    mapa = np.zeros((int(folha.height*escala)+3, int(folha.width*escala)+3), np.uint8)
    cv2.polylines(mapa, list(np.round(folha.points[curtos].astype(float)*escala*16).astype(np.int32)), False, 255, 1, cv2.LINE_8, 4)
    _, _, medidas, _ = cv2.connectedComponentsWithStats(mapa, connectivity=8)
    x, y, w, h = medidas[1:, :4].T/escala
    lado = np.maximum(w, h)
    certos = (lado >= TAMANHO[0]) & (lado <= TAMANHO[1]+1) & (np.minimum(w, h) >= 2)
    return np.stack([x, y, x+w-1/escala, y+h-1/escala], 1)[certos]


def procurar(folha):
    """Desenhos da planta parecidos com uma referência: [(equipamento, x, y, lado, semelhança)]."""
    if not len(folha):
        return []
    run = derived(folha, 'runs', _runs)
    curtos = np.flatnonzero((run <= legend.CURTO) & (folha.length <= TAMANHO[1]*3.2))
    if not len(curtos):
        return []
    malha, saida, vezes = Grid(folha.middle[curtos], 16.), [], {}
    for quadro in _soltos(folha, curtos):
        largura, altura = quadro[2]-quadro[0], quadro[3]-quadro[1]
        proporcao = max(largura, .1)/max(altura, .1)
        possiveis = [(e, letras, formas) for e, letras, giros in _biblioteca() if (formas := [f for p, f in giros if .85 <= proporcao/p <= 1.18])]
        if any(letras for _, letras, _ in possiveis):
            textos = {p['text'].strip().upper() for p in folha.words_within(quadro[:2]-1, quadro[2:]+1)}
            possiveis = [p for p in possiveis if not p[1] or set(p[1]) & textos]
        if not possiveis:
            continue
        lado, centro, melhor = max(largura, altura), (quadro[:2]+quadro[2:])/2, None
        tracos = curtos[malha.pairs(centro[None], lado/2+.5)[1]]
        tracos = tracos[(folha.low[tracos] >= quadro[:2]-.5).all(axis=1) & (folha.high[tracos] <= quadro[2:]+.5).all(axis=1)]
        if not 2 <= len(tracos) <= 400:
            continue
        tela = np.full((LADO, LADO), 255, np.uint8)
        cv2.polylines(tela, list(np.round(((folha.points[tracos].astype(float)-centro)/lado*.9+.5)*LADO*16).astype(np.int32)), False, 0, 1, cv2.LINE_8, 4)
        tinta, longe = _quadro(tela == 0)
        for equipamento, _, formas in possiveis:
            nota = max(min(float((d[tinta] <= 1.9).mean()), float((longe[t] <= 1.9).mean())) for t, d in formas)
            if nota >= MINIMO and (melhor is None or nota > melhor[4]):
                melhor = (equipamento, float(centro[0]), float(centro[1]), float(lado), round(nota, 4))
        if melhor:
            saida.append(melhor)
            vezes[melhor[0]] = vezes.get(melhor[0], 0)+1
    return [s for s in saida if vezes[s[0]] <= MAXIMO]
