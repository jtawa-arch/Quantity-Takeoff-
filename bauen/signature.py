"""Busca de símbolos iguais pela assinatura do desenho vetorial, sem comparar imagem.

A assinatura não depende de posição, escala ou rotação: quantidade de segmentos e
arcos, proporção do contorno, resumo da geometria normalizada e as junções entre
traços (razão dos comprimentos e ângulo). Cada junção da amostra aponta, pelo índice
da folha, os lugares onde o símbolo pode estar. Cada lugar é conferido nos dois
sentidos: o que falta do símbolo e o que sobra dentro dele.
"""
import hashlib
import math
import re

import cv2
import numpy as np

from .sheet import Grid, components
from .tasks import progress

ENGINE = 'signature-v1'
SPACING = 1.5                  # Distância, em pontos, entre as amostras de cada traço.
TOUCH = .35                    # Pontas mais próximas do que isto são a mesma junção.
MAX_DEGREE = 12                # Pontas com mais traços são hachura, não símbolo.
MAX_HYPOTHESES = 600_000
MAX_RESULTS = 3000
MAX_STROKES = 1000
CLOSE_SCALES = (.80, 1.25)     # Símbolo simples: só tamanhos próximos.
WIDE_SCALES = (.40, 2.60)      # Símbolo característico: também a legenda em outra escala.
ALIGNED = math.cos(math.radians(24))
SAME_TONE, NEAR_TONE = .12, .36  # Diferença de cor aceita; a maior é só para legenda pintada em outro tom.


def derived(sheet, name, build):
    """Índice calculado uma vez por folha e reaproveitado por todas as buscas."""
    with sheet.lock:
        if name not in sheet.extra:
            sheet.extra[name] = build(sheet)
        return sheet.extra[name]


def spread(points, length, spacing):
    """Amostras regulares ao longo dos traços: posição, direção, traço de origem e comprimento."""
    count = np.maximum(1, np.ceil(length/spacing)).astype(np.int64)
    owner = np.repeat(np.arange(len(points)), count)
    rank = np.arange(len(owner)) - np.repeat(np.cumsum(count)-count, count)
    at = (rank+.5) / count[owner] * 8
    cell = np.minimum(at.astype(np.int64), 7)
    start, step = points[owner, cell], points[owner, cell+1] - points[owner, cell]
    return (start + step*(at-cell)[:, None], step/np.maximum(np.hypot(*step.T), 1e-9)[:, None],
            owner, (length/count)[owner])


def _touching(sheet):
    """Pares de traços com uma ponta em comum: traço e ponta (0 ou 1) de cada lado."""
    n = len(sheet)
    ends = np.concatenate([sheet.points[:, 0], sheet.points[:, 8]]).astype(float)
    q, f = Grid(ends, 1.).pairs(ends, TOUCH)
    keep = (q < f) & (q % max(n, 1) != f % max(n, 1))
    q, f = q[keep], f[keep]
    degree = np.bincount(np.concatenate([q, f]), minlength=2*n)
    return q, f, degree


def _runs(sheet):
    """Comprimento da linha reta a que cada segmento pertence, somando os pedaços emendados.

    Cabos e paredes chegam ao PDF picados em muitos comandos; o comprimento total
    os separa dos traços de um símbolo. O diâmetro interno de um aparelho redondo
    não conta como cabo, mesmo quando um cabo continua a mesma linha.
    """
    n = len(sheet)
    q, f, _ = derived(sheet, 'touching', _touching)
    i, j = q % n if n else q, f % n if n else f
    vector = (sheet.points[:, 8] - sheet.points[:, 0]).astype(float)
    line = ~sheet.kind
    near = np.abs(sheet.palette[:, None] - sheet.palette[None]).max(axis=2) <= .12
    cross = np.abs(vector[i, 0]*vector[j, 1] - vector[i, 1]*vector[j, 0])
    straight = line[i] & line[j] & (cross <= sheet.length[i]*sheet.length[j]*.025) & near[sheet.tone[i], sheet.tone[j]]
    label = components(n, i[straight], j[straight])
    run = np.bincount(label, weights=np.where(line, sheet.length, 0), minlength=n)[label]
    run[~line] = 0
    # Segmento com as duas pontas na mesma cadeia de arcos: diâmetro do aparelho.
    both = sheet.kind[i] & sheet.kind[j]
    chain = components(n, i[both], j[both])
    inner = line[i] & sheet.kind[j]
    outer = sheet.kind[i] & line[j]
    owner = np.concatenate([i[inner], j[outer]])
    side = np.concatenate([q[inner] // n, f[outer] // n]) if n else owner
    ring = np.concatenate([chain[j[inner]], chain[i[outer]]])
    key = owner*n + ring
    first, second = np.unique(key[side == 0]), np.unique(key[side == 1])
    run[np.intersect1d(first, second, assume_unique=True) // max(n, 1)] = 0
    return run


class Joints:
    """Junções entre traços, indexadas pela razão dos comprimentos e pelo ângulo."""
    RATIO = .05
    TURN = math.radians(4)

    def __init__(self, i, j, corner, far_i, far_j, kinds):
        leg_i, leg_j = far_i - corner, far_j - corner
        size_i, size_j = np.abs(leg_i), np.abs(leg_j)
        keep = (np.minimum(size_i, size_j) > .25)
        i, j, corner, far_i, far_j = (v[keep] for v in (i, j, corner, far_i, far_j))
        leg_i, leg_j, size_i, size_j = leg_i[keep], leg_j[keep], size_i[keep], size_j[keep]
        # A perna maior vem primeiro; em empate, a junção entra nas duas ordens.
        swap = size_j > size_i
        tie = np.minimum(size_i, size_j)/np.maximum(size_i, size_j) > .88
        rows = np.concatenate([np.arange(len(i)), np.flatnonzero(tie)])
        swap = np.concatenate([swap, ~swap[tie]])
        pick = lambda a, b: np.where(swap, b[rows], a[rows])
        self.i, self.j = pick(i, j), pick(j, i)
        self.corner, self.far_i, self.far_j = corner[rows], pick(far_i, far_j), pick(far_j, far_i)
        first, second = pick(leg_i, leg_j), pick(leg_j, leg_i)
        self.size, self.small = np.abs(first), np.abs(second)
        self.ratio = np.log(self.size/self.small)
        self.turn = np.angle(second/first)
        self.kinds = kinds[self.i]*2 + kinds[self.j]

    def __len__(self):
        return len(self.i)

    def index(self):
        self.turns = int(round(2*math.pi/self.TURN))
        self.code = self._code(self.kinds, np.floor(self.ratio/self.RATIO), np.floor((self.turn+math.pi)/self.TURN))
        self.order = np.argsort(self.code, kind='stable')
        self.sorted = self.code[self.order]
        return self

    def _code(self, kinds, ratio, turn):
        return ((kinds.astype(np.int64) << 16) + np.clip(ratio, -8, 200).astype(np.int64) + 8) * self.turns + turn.astype(np.int64) % self.turns

    def like(self, other, k):
        """Junções desta folha com a mesma assinatura da junção ``k`` de ``other``."""
        # Desenhos arredondados a 0,12 pt erram mais quanto menor a perna.
        slack = .12/max(.3, float(other.small[k]))
        ratio, turn = float(other.ratio[k]), float(other.turn[k])
        tolerance, sweep = .05+slack, math.radians(3)+slack
        a = np.arange(math.floor((ratio-tolerance)/self.RATIO), math.floor((ratio+tolerance)/self.RATIO)+1)
        b = np.arange(math.floor((turn-sweep+math.pi)/self.TURN), math.floor((turn+sweep+math.pi)/self.TURN)+1)
        codes = np.unique(self._code(np.full(len(a)*len(b), int(other.kinds[k])), np.repeat(a, len(b)), np.tile(b, len(a))))
        low, high = np.searchsorted(self.sorted, codes, 'left'), np.searchsorted(self.sorted, codes, 'right')
        rows = np.concatenate([self.order[u:v] for u, v in zip(low, high)] or [np.empty(0, np.int64)])
        difference = np.abs(np.angle(np.exp(1j*(self.turn[rows]-turn))))
        return rows[(np.abs(self.ratio[rows]-ratio) <= tolerance) & (difference <= sweep)]


def _plane(points):
    return points[..., 0].astype(float) + 1j*points[..., 1].astype(float)


def _sheet_joints(sheet):
    n = len(sheet)
    q, f, degree = derived(sheet, 'touching', _touching)
    keep = (degree[q] <= MAX_DEGREE) & (degree[f] <= MAX_DEGREE)
    q, f = q[keep], f[keep]
    plane = np.concatenate([_plane(sheet.points[:, 0]), _plane(sheet.points[:, 8])])
    other = np.concatenate([_plane(sheet.points[:, 8]), _plane(sheet.points[:, 0])])
    return Joints(q % max(n, 1), f % max(n, 1), (plane[q]+plane[f])/2, other[q], other[f], sheet.kind).index()


class Cloud:
    """Amostras de tinta de uma folha, nas cores do símbolo procurado."""

    def __init__(self, sheet, rows, run):
        points, tangent, owner, weight = spread(sheet.points[rows].astype(float), sheet.length[rows], SPACING)
        self.points, self.tangent, self.half = points, tangent, weight/2
        self.row = rows[owner]
        self.run, self.filled, self.tone = run[self.row], sheet.filled[self.row], sheet.tone[self.row]
        self.grid = Grid(points, 2.)

    def nearest(self, query, tangent, filled, tones, tolerance, limit, reach=1.):
        """Distância assinada de cada consulta ao traço compatível mais próximo (inf quando falta).

        ``tones`` diz, por consulta, quais cores da folha servem; ``None`` aceita todas as da nuvem.
        """
        q, f = self.grid.pairs(query, tolerance*reach + SPACING/2)
        delta = self.points[f] - query[q]
        t = self.tangent[f]
        across = delta[:, 0]*t[:, 1] - delta[:, 1]*t[:, 0]
        along = np.abs((delta*t).sum(axis=1))
        ok = ((np.abs(across) <= tolerance[q]*reach) & (along <= self.half[f] + tolerance[q])
              & (np.abs((t*tangent[q]).sum(axis=1)) >= ALIGNED)
              & (self.run[f] <= limit[q]) & (self.filled[f] == filled[q]))
        if tones is not None:
            ok &= tones[q, self.tone[f]]
        q, f, across = q[ok], f[ok], across[ok]
        order = np.lexsort((np.abs(across), q))
        q, f, across = q[order], f[order], across[order]
        first = np.r_[True, q[1:] != q[:-1]] if len(q) else np.zeros(0, bool)
        distance = np.full(len(query), np.inf)
        normal = np.zeros((len(query), 2))
        q, f, across = q[first], f[first], across[first]
        distance[q] = across
        normal[q, 0], normal[q, 1] = self.tangent[f, 1], -self.tangent[f, 0]
        return distance, normal


def normalized_words(words):
    """Texto interno do símbolo; números variam entre exemplares e viram #."""
    return sorted(re.sub(r'\d+', '#', w['text'].upper()) for w in words if re.search(r'\w', w['text']))


def page_box(box, width, height):
    """Retângulo normalizado em pontos; recusa valores fora da página."""
    try:
        x, y, w, h = (float(box[k])*s for k, s in zip(('x', 'y', 'width', 'height'), (width, height, width, height)))
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError('Área de seleção inválida.') from exc
    if not (all(math.isfinite(v) for v in (x, y, w, h)) and 0 <= x < width and 0 <= y < height and w > 0 and h > 0
            and x+w <= width+.02 and y+h <= height+.02):
        raise ValueError('Seleção fora da página.')
    return np.array([x, y]), np.array([x+w, y+h])


def valid_score(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not .65 <= value <= .99:
        raise ValueError('Sensibilidade deve ficar entre 65% e 99%.')
    return float(value)


def _whole_drawings(sheet, rows, run, span):
    """Tira da amostra as pontas de desenhos vizinhos que couberam no retângulo."""
    if len(rows) < 4:
        return rows
    n = len(sheet)
    q, f, _ = derived(sheet, 'touching', _touching)
    i, j = q % n, f % n
    chosen = np.zeros(n, bool)
    chosen[rows] = True
    label = components(n, i[chosen[i] & chosen[j]], j[chosen[i] & chosen[j]])
    # Encosta em um traço que ficou fora do retângulo e não é cabo.
    i, j = np.concatenate([i, j]), np.concatenate([j, i])
    leaving = np.unique(label[i[chosen[i] & ~chosen[j] & (run[j] <= span)]])
    stay = rows[~np.isin(label[rows], leaving)]
    return stay if len(stay) >= 3 and sheet.length[stay].sum() >= .6*sheet.length[rows].sum() else rows


class Model:
    """Símbolo ensinado: os traços da amostra, medidos a partir do centro do desenho."""
    slack = SAME_TONE

    def __init__(self, sheet, box):
        low, high = page_box(box, sheet.width, sheet.height)
        span = 1.5*float((high-low).max())
        chosen = np.flatnonzero((sheet.middle >= low).all(axis=1) & (sheet.middle <= high).all(axis=1)
                                & (sheet.low >= low-.35).all(axis=1) & (sheet.high <= high+.35).all(axis=1))
        chroma = sheet.palette.max(axis=1) - sheet.palette.min(axis=1)
        coloured = chosen[chroma[sheet.tone[chosen]] >= .20]
        if len(coloured) >= 3:
            chosen = coloured                  # Linhas cinzas da arquitetura são fundo.
        run = derived(sheet, 'runs', _runs)
        wire = run[chosen] > span
        self.ignored = int(wire.sum())
        self.sheet, self.span = sheet, span
        self._measure(_whole_drawings(sheet, chosen[~wire], run, span))

    def _measure(self, rows):
        sheet = self.sheet
        self.rows = rows
        self.length, self.kind, self.filled = sheet.length[rows], sheet.kind[rows], sheet.filled[rows]
        self.tone, self.palette = sheet.tone[rows], sheet.palette
        self.usable = 3 <= len(rows) <= MAX_STROKES and self.length.sum() >= 6
        if not len(rows):
            return
        self.low, self.high = sheet.low[rows].min(axis=0).astype(float), sheet.high[rows].max(axis=0).astype(float)
        self.centre = (self.low+self.high)/2
        self.half = np.maximum((self.high-self.low)/2, .1)
        self.points = sheet.points[rows].astype(float) - self.centre
        self.words = normalized_words(self._inner_words(sheet, self.low, self.high))
        self.diagonal = float(np.hypot(*(2*self.half)))

    @staticmethod
    def _inner_words(sheet, low, high):
        return [w for w in sheet.words_within(low, high) if len(w['text']) <= 5
                and w['w'] <= (high[0]-low[0])*1.1 and w['h'] <= (high[1]-low[1])*1.25]

    def simpler(self):
        """Recortes menores da mesma amostra: só a cor principal; só o desenho maior e o que há dentro dele."""
        sheet, seen = self.sheet, {self.rows.tobytes()}
        ink = np.bincount(self.tone, weights=self.length, minlength=len(self.palette))
        near = np.abs(self.palette-self.palette[ink.argmax()]).max(axis=1) <= .12
        n = len(self.rows)
        for rows in (self.rows, self.rows[near[self.tone]]):
            ends = sheet.points[rows][:, [0, 8]].transpose(1, 0, 2).reshape(-1, 2).astype(float)
            q, f = Grid(ends, 1.).pairs(ends, TOUCH)
            label = components(len(rows), q % len(rows), f % len(rows))
            main = rows[label == np.bincount(label, weights=sheet.length[rows]).argmax()]
            low, high = sheet.low[main].min(axis=0)-.5, sheet.high[main].max(axis=0)+.5
            core = rows[(sheet.low[rows] >= low).all(axis=1) & (sheet.high[rows] <= high).all(axis=1)]
            for part in (rows, core):
                if len(part) < n and part.tobytes() not in seen:
                    seen.add(part.tobytes())
                    other = object.__new__(Model)
                    other.sheet, other.span, other.ignored, other.slack = sheet, self.span, self.ignored, self.slack
                    other._measure(part)
                    if other.usable:
                        yield other

    @property
    def background(self):
        """Parte do símbolo pintada com outra cor (fundo cinza, meio quadrado cheio)."""
        own = np.unique(self.tone)
        return _painted(self.sheet, np.abs(self.palette[:, None]-self.palette[own][None]).max(axis=2).min(axis=1) > .12,
                        self.centre[None], self.half[None])[0]

    def joints(self):
        """Junções da própria amostra, nas coordenadas dela."""
        z = _plane(self.points[:, [0, 8]])
        n = len(z)
        ends, other = np.concatenate([z[:, 0], z[:, 1]]), np.concatenate([z[:, 1], z[:, 0]])
        touch = np.abs(ends[:, None]-ends[None]) <= TOUCH*1.5
        q, f = np.nonzero(np.triu(touch, 1))
        keep = q % n != f % n
        q, f = q[keep], f[keep]
        return Joints(q % n, f % n, (ends[q]+ends[f])/2, other[q], other[f], self.kind)

    @property
    def signature(self):
        """Resumo do símbolo, igual em qualquer posição, escala ou rotação."""
        points, _, owner, weight = spread(self.points, self.length, max(.5, self.diagonal/40))
        total = weight.sum()
        centroid = (points*weight[:, None]).sum(axis=0)/total
        relative = points-centroid
        radius = math.sqrt(float(((relative**2).sum(axis=1)*weight).sum()/total))
        spreads = np.linalg.eigvalsh((relative*weight[:, None]).T @ relative / total)
        middle = np.hypot(*(self.points[:, 4]-centroid).T)/radius
        parts = sorted(f'{int(k)}{int(f)}{m:.1f}{s:.1f}' for k, f, m, s in
                       zip(self.kind, self.filled, middle, self.length/radius))
        return {'segments': int((~self.kind).sum()), 'arcs': int(self.kind.sum()),
                'proportion': round(math.sqrt(max(0., spreads[0])/max(spreads[1], 1e-9)), 2),
                'hash': hashlib.sha1('|'.join([*parts, *self.words]).encode()).hexdigest()[:12]}

    @property
    def distinctive(self):
        """Desenho que não se confunde com arquitetura quando muda de tamanho."""
        lengths = np.unique(np.round(np.log(self.length)*4))
        return len(self.rows) >= 6 and len(lengths) >= 3

    def distance_map(self):
        """Distância de cada ponto do quadro da amostra ao traço mais próximo, em pontos."""
        margin = 1.5
        step = max(.08, self.diagonal/420)
        size = np.ceil((2*self.half+2*margin)/step).astype(int)+1
        canvas = np.full((size[1], size[0]), 255, np.uint8)
        pixels = np.round((self.points+self.half+margin)/step*16).astype(np.int32)
        cv2.polylines(canvas, list(pixels), False, 0, 1, cv2.LINE_8, 4)
        return cv2.distanceTransform(canvas, cv2.DIST_L2, 5)*step, step, margin


def _painted(sheet, tones, centres, halves):
    """Fração de cada quadro coberta por manchas das cores indicadas que cabem inteiras nele."""
    grid = derived(sheet, 'patches', lambda s: Grid(s.patch_middle, 8.))
    total = np.zeros(len(centres))
    q, f = grid.pairs(centres, halves.max(axis=1)*1.1)
    inside = (np.abs(sheet.patch_middle[f]-centres[q])+sheet.patch_half[f] <= halves[q]*1.12+.4).all(axis=1)
    keep = inside & tones[sheet.patch_tone[f]]
    np.add.at(total, q[keep], sheet.patch_area[f[keep]])
    return np.minimum(1, total/(4*halves.prod(axis=1)))


class Matches(list):
    """Achados com o relatório da busca."""

    def __init__(self, values, report):
        super().__init__(values)
        self.report = report


def _tone_table(model, sheet):
    """Linha: cor da folha da amostra. Coluna: cor da folha pesquisada. Verdadeiro quando são a mesma."""
    return np.abs(model.palette[:, None]-sheet.palette[None]).max(axis=2) <= model.slack


def _hypotheses(model, sheet, joints, usable, scales, limit):
    """Posições possíveis (z → a·z + b) apontadas pelas junções mais raras da amostra."""
    own = model.joints()
    options = []
    for k in np.flatnonzero(own.small >= max(.8, model.diagonal*.05)) if len(own) else ():
        rows = joints.like(own, k)
        scale = joints.size[rows]/own.size[k]
        rows = rows[usable[joints.i[rows]] & usable[joints.j[rows]] & (scale >= scales[0]*.93) & (scale <= scales[1]*1.07)]
        options.append((len(rows)*(1+3/float(own.small[k])), int(k), rows))
    options.sort(key=lambda o: o[0])
    parts, used, total, truncated = [], {}, 0, False
    for _, k, rows in options:
        i, j = int(own.i[k]), int(own.j[k])
        if not len(rows) or used.get(i, 0)+used.get(j, 0) > 1 and len(parts) >= 2:
            continue                           # Âncoras em traços diferentes resistem a trechos encobertos.
        if total+len(rows) > limit and parts:
            break
        if len(rows) > limit:
            rows, truncated = rows[:limit], True
        used[i], used[j] = used.get(i, 0)+1, used.get(j, 0)+1
        source = np.array([own.far_i[k], own.corner[k], own.far_j[k]])
        target = np.stack([joints.far_i[rows], joints.corner[rows], joints.far_j[rows]], axis=1)
        parts.append(_fit(source, target))
        total += len(rows)
        if len(parts) == 6:
            break
    if not parts:                              # Sem cantos: cada traço da amostra vira a própria âncora.
        order = np.argsort(-model.length)[:4]
        for k in order:
            rows = np.flatnonzero(usable & (sheet.kind == model.kind[k]) & (sheet.length >= model.length[k]*scales[0])
                                  & (sheet.length <= model.length[k]*scales[1]))
            if total+2*len(rows) > limit:
                truncated = True
                rows = rows[:max(0, (limit-total)//2)]
            source = _plane(model.points[k][[0, 4, 8]])
            target = _plane(sheet.points[rows][:, [0, 4, 8]])
            parts += [_fit(source, target), _fit(source, target[:, ::-1])]
            total += 2*len(rows)
    a, b, error = (np.concatenate(v) for v in zip(*parts))
    return a, b, error, total, truncated


def _fit(source, target):
    """Semelhança (giro, escala e posição) por mínimos quadrados, uma por linha de ``target``."""
    mean = source.mean()
    centre = target.mean(axis=1)
    s, t = source-mean, target-centre[:, None]
    a = (t*np.conj(s)).sum(axis=1)/(np.abs(s)**2).sum()
    return a, centre-a*mean, np.abs(t-a[:, None]*s).max(axis=1) if len(target) else np.zeros(0)


def _place(a, b, points):
    z = a[:, None]*_plane(points)[None] + b[:, None]
    return np.stack([z.real, z.imag], axis=-1).reshape(-1, 2)


def _turn(a, tangent):
    z = (a/np.abs(a))[:, None]*_plane(tangent)[None]
    return np.stack([z.real, z.imag], axis=-1).reshape(-1, 2)


class _Verifier:
    """Compara a amostra com a tinta da folha em cada posição possível."""

    def __init__(self, model, sheet, rows, run):
        self.model, self.sheet, self.run = model, sheet, run
        self.tones = _tone_table(model, sheet)
        self.one_tone = len({tuple(self.tones[t]) for t in np.unique(model.tone)}) == 1
        self.cloud = Cloud(sheet, rows, run)
        self.rows = rows
        self.spacing = max(.5, model.length.sum()/170)
        self.points, self.tangent, self.owner, self.weight = spread(model.points, model.length, self.spacing)

    def tolerance(self, scale):
        return np.clip(.022*self.model.diagonal*scale, .30, .75)*np.maximum(1, np.sqrt(scale))

    def measure(self, a, b, which, reach=1.):
        scale = np.abs(a)
        count = len(which)
        owner = self.owner[which]
        query = _place(a, b, self.points[which])
        distance, normal = self.cloud.nearest(
            query, _turn(a, self.tangent[which]), np.tile(self.model.filled[owner], len(a)),
            None if self.one_tone else np.tile(self.tones[self.model.tone[owner]], (len(a), 1)),
            np.repeat(self.tolerance(scale), count), np.repeat(self.model.span*scale, count), reach)
        return distance.reshape(len(a), count), normal.reshape(len(a), count, 2)

    def shared(self, one, others):
        """Maior parte da tinta de um achado (a, b, traços vistos) que já pertence a um dos outros."""
        a, _, seen = one
        ink, weight = self.ink(one), self.weight[seen]
        return max(float(((np.hypot(*(ink[:, None]-self.ink(other)[None]).transpose(2, 0, 1)).min(axis=1)
                           < .6*self.spacing*max(abs(a), abs(other[0]))+self.tolerance(abs(a)))*weight).sum()/weight.sum()) for other in others)

    def ink(self, found):
        a, b, seen = found
        return _place(np.array([a]), np.array([b]), self.points[seen])

    def probes(self, count):
        """Amostras espalhadas pelos traços mais longos, uma por traço enquanto houver."""
        order = np.argsort(-self.model.length, kind='stable')
        middle = [int(np.flatnonzero(self.owner == k)[(self.owner == k).sum()//2]) for k in order[:count]]
        rest = [i for i in np.linspace(0, len(self.owner)-1, count*2).round().astype(int) if i not in middle]
        return np.array(middle+rest[:max(0, count-len(middle))])

    def coverage(self, distance):
        """Parte do símbolo presente: pela tinta e pelo número de traços, o que for menor."""
        hit = np.isfinite(distance)
        ink = (hit*self.weight).sum(axis=1)/self.weight.sum()
        strokes = len(self.model.rows)
        share = np.zeros((len(hit), strokes))
        for k in range(len(self.owner)):
            share[:, self.owner[k]] += hit[:, k]*self.weight[k]
        share /= np.bincount(self.owner, weights=self.weight, minlength=strokes)
        return np.minimum(ink, np.minimum(1, share/.8).mean(axis=1))

    def refine(self, a, b, distance, normal):
        """Ajuste fino do giro, da escala e da posição pelos traços já encontrados."""
        hit = np.isfinite(distance)
        s = _plane(self.points)
        weight = hit*self.weight
        nx, ny = normal[..., 0], normal[..., 1]
        row = np.stack([nx*s.real+ny*s.imag, ny*s.real-nx*s.imag, nx, ny], axis=-1)
        # n·(p − alvo) = 0; ``distance`` é o deslocamento que falta na direção da normal.
        missing = np.where(hit, distance, 0)
        gram = np.einsum('hk,hki,hkj->hij', weight, row, row)
        size = self.model.diagonal**2/4
        gram += np.diag([size, size, 1, 1])*(self.weight.sum()*1e-3)
        step = np.linalg.solve(gram, np.einsum('hk,hki,hk->hi', weight, row, missing)[..., None])[..., 0]
        return a+step[:, 0]+1j*step[:, 1], b+step[:, 2]+1j*step[:, 3]

    def precision(self, a, b):
        """Parte da tinta dentro do símbolo encontrado que também existe na amostra."""
        model, sheet = self.model, self.sheet
        if not hasattr(self, 'field'):
            self.field, self.step, self.margin = model.distance_map()
            self.middles = Grid(sheet.points[self.rows, 4].astype(float), 4.)
        scale = np.abs(a)
        centre = np.stack([b.real, b.imag], axis=1)
        h, f = self.middles.pairs(centre, model.diagonal*scale/2+.5)
        row = self.rows[f]
        keep = (sheet.length[row] <= model.diagonal*scale[h]*1.7+1) & (self.run[row] <= model.span*scale[h])
        h, row = h[keep], row[keep]
        local = (_plane(sheet.points[row])-b[h, None])/a[h, None]
        slack = (.35/scale[h])[:, None]
        inside = ((np.abs(local.real) <= model.half[0]+slack) & (np.abs(local.imag) <= model.half[1]+slack)).all(axis=1)
        h, row, local = h[inside], row[inside], local[inside]
        column = np.clip(((local.real+model.half[0]+self.margin)/self.step).round().astype(int), 0, self.field.shape[1]-1)
        line = np.clip(((local.imag+model.half[1]+self.margin)/self.step).round().astype(int), 0, self.field.shape[0]-1)
        tolerance = self.tolerance(scale)/scale
        extra = (self.field[line, column] > tolerance[h, None]*1.15+self.step).mean(axis=1)
        ink = np.bincount(h, weights=sheet.length[row], minlength=len(a))
        foreign = np.bincount(h, weights=sheet.length[row]*np.where(extra > .25, np.maximum(extra, .5), 0), minlength=len(a))
        return 1-foreign/np.maximum(ink, 1e-9)


def find(model, sheet, min_score=.86, region=None, scales=None):
    """Todas as ocorrências do símbolo na folha, com posição, giro, escala e semelhança de 0 a 1.

    Devolve ``None`` quando a amostra não tem traços suficientes para uma assinatura.
    Se só a própria amostra aparece, o recorte pode ter levado peças vizinhas: a busca
    repete com o desenho principal dela.
    """
    if not model.usable:
        return None
    found = _find(model, sheet, min_score, region, scales)
    if len(found) > 1 or found.report['truncated']:
        return found
    best = found
    for other in model.simpler():
        again = _find(other, sheet, min_score, region, scales)
        if len(again) > 1 and sum(m['score'] for m in again) > sum(m['score'] for m in best):
            again.report['sample_reduced'] = len(model.rows)-len(other.rows)
            best = again
    return best


def _find(model, sheet, min_score, region, scales):
    min_score = valid_score(min_score)
    area = page_box(region, sheet.width, sheet.height) if region is not None else None
    report = {'engine': ENGINE, 'sample_strokes': len(model.rows), 'ignored_connections': model.ignored,
              'hypotheses': 0, 'truncated': False, 'rejected_by_context': 0}
    report['signature'] = model.signature
    if not len(sheet):
        return Matches([], report)
    scales = scales or (WIDE_SCALES if model.distinctive else CLOSE_SCALES)
    run = derived(sheet, 'runs', _runs)
    joints = derived(sheet, 'joints', _sheet_joints)
    usable = _tone_table(model, sheet)[np.unique(model.tone)].any(axis=0)[sheet.tone]
    rows = np.flatnonzero(usable & (sheet.length <= model.diagonal*scales[1]*1.8+2))
    if not len(rows):
        return Matches([], report)
    progress(30, 'Comparando assinaturas…')
    a, b, error, report['hypotheses'], report['truncated'] = _hypotheses(model, sheet, joints, usable, scales, MAX_HYPOTHESES)
    scale = np.abs(a)
    keep = ((scale >= scales[0]) & (scale <= scales[1]) & (error <= .4+.05*model.diagonal*scale)
            & (b.real >= 0) & (b.real <= sheet.width) & (b.imag >= 0) & (b.imag <= sheet.height))
    if area is not None:
        keep &= (b.real >= area[0][0]) & (b.real <= area[1][0]) & (b.imag >= area[0][1]) & (b.imag <= area[1][1])
    a, b = a[keep], b[keep]
    cell = np.stack([np.round(b.real/.4), np.round(b.imag/.4), np.round(np.angle(a)*60) % 377,
                     np.round(np.log(np.abs(a))*40)], axis=1).astype(np.int64)
    if len(cell):
        cell -= cell.min(axis=0)
        width = cell.max(axis=0)+1
        code = ((cell[:, 0]*width[1]+cell[:, 1])*width[2]+cell[:, 2])*width[3]+cell[:, 3]
        _, first = np.unique(code, return_index=True)
        a, b = a[first], b[first]
    required = max(.78, min(.97, min_score))
    check = _Verifier(model, sheet, rows, run)
    # Poucos pontos por vez: a maior parte das posições cai nas primeiras conferências.
    probes = check.probes(12)
    misses = np.zeros(len(a))
    allowed = len(probes)*(1-required)+1.5
    for group in np.array_split(probes, 4):
        if not len(a):
            break
        near = np.concatenate([np.isfinite(check.measure(a[s:s+60000], b[s:s+60000], group, 1.8)[0]).sum(axis=1)
                               for s in range(0, len(a), 60000)])
        misses += len(group)-near
        alive = misses <= allowed
        a, b, misses = a[alive], b[alive], misses[alive]
    everything = np.arange(len(check.points))
    accepted = []
    for start in range(0, len(a), 1500):
        progress(40+int(45*start/max(1, len(a))), 'Conferindo cada posição encontrada…')
        pa, pb = a[start:start+1500], b[start:start+1500]
        for reach in (2., 1.5):
            distance, normal = check.measure(pa, pb, everything, reach)
            pa, pb = check.refine(pa, pb, distance, normal)
        distance, _ = check.measure(pa, pb, everything)
        coverage = check.coverage(distance)
        good = (coverage >= required) & (np.abs(pa) >= scales[0]*.98) & (np.abs(pa) <= scales[1]*1.02)
        pa, pb, distance, coverage = pa[good], pb[good], distance[good], coverage[good]
        if not len(pa):
            continue
        hit = np.isfinite(distance)
        error = np.where(hit, np.abs(distance), 0).sum(axis=1)/hit.sum(axis=1)
        precision = check.precision(pa, pb)
        accepted += zip(pa, pb, coverage, precision, error, hit)
    return Matches(_decide(model, sheet, accepted, check, min_score, report), report)


# "Quase igual": o desenho inteiro da amostra está lá, mas há traço a mais dentro do quadro. Pode
# ser um símbolo vizinho encostado (avisador sobre acionador) ou outro símbolo que contém este.
# Não é achado: vai à parte, em ``report['quase']``, para quem chamou mandar conferir.
NEAR_COVERAGE, NEAR_PRECISION, NEAR_SCORE = .97, .80, .80


def _decide(model, sheet, accepted, check, min_score, report):
    """Pontua, confere o texto interno e deixa uma só ocorrência por lugar."""
    candidates, conflicts, almost = [], [], []
    clean = .975 if min_score >= .86 else .975-(.86-min_score)*.6
    for a, b, coverage, precision, error, seen in accepted:
        scale = abs(a)
        centre = np.array([b.real, b.imag])
        if precision < clean and not (coverage >= NEAR_COVERAGE and precision >= NEAR_PRECISION):
            conflicts.append(centre)
            continue
        angle = math.degrees(math.atan2(a.imag, a.real)) % 360
        angle = round(angle/90)*90 % 360 if abs(angle-round(angle/90)*90) < .5 else angle
        relative = min(1., error/float(check.tolerance(np.array([scale]))[0]))
        score = .60*coverage+.30*precision+.10*(1-relative**2)-min(.09, .1*abs(math.log(scale)) if abs(scale-1) > .02 else 0)
        (candidates if precision >= clean else almost).append([score, centre, angle, scale, coverage, precision, error, (a, b, seen)])
    order = lambda c: (-round(c[0], 3), min(c[2], 360-c[2]))
    candidates.sort(key=order)
    almost.sort(key=order)
    background = model.background
    others = ~_tone_table(model, sheet)[np.unique(model.tone)].any(axis=0)
    out, near_out, places, kept = [], [], np.empty((0, 2)), []
    radius = max(1.2, .35*2*float(model.half.min()))
    reported = np.empty((0, 2))

    def judge(score, centre, angle, scale, found, floor):
        """A nota final no lugar, ou None quando o lugar já é de outro achado ou o desenho é outro."""
        apart = np.hypot(*(places-centre).T)
        if len(places) and apart.min() < radius*min(1.5, max(.6, scale)):
            return None
        # O mesmo desenho lido em outro giro usa traços que já são de um achado melhor.
        touching = np.flatnonzero(apart < model.diagonal*scale)
        if len(touching) and check.shared(found, [kept[i] for i in touching]) > .5:
            return None
        half = model.half*scale
        if abs(math.sin(math.radians(angle))) > .7:
            half = half[::-1]
        words = normalized_words(Model._inner_words(sheet, centre-half, centre+half))
        if words != model.words:
            if words and not set(words) & set(model.words):
                conflicts.append(centre)       # Mesmo contorno com outra letra é outro equipamento.
                return None
            score -= .12                       # Sem a letra da amostra: precisa de conferência.
        if abs(_painted(sheet, others, centre[None], half[None])[0]-background) > .2:
            score -= .12                       # Mesmo contorno com outro fundo costuma ser outro equipamento.
        return score if score >= floor else None

    def row(score, centre, angle, scale, coverage, precision, error):
        return {'x': round(float(centre[0])/sheet.width, 7), 'y': round(float(centre[1])/sheet.height, 7),
                'score': round(float(min(1., score)), 4), 'coverage': round(float(coverage), 4),
                'precision': round(float(precision), 4), 'angle': round(angle, 2), 'scale': round(float(scale), 4),
                'error_pt': round(float(error), 3), 'size_pt': round(float(2*model.half.max()*scale), 2),
                'method': 'vector-signature', 'engine': ENGINE}

    for score, centre, angle, scale, coverage, precision, error, found in candidates:
        score = judge(score, centre, angle, scale, found, min_score)
        if score is None:
            continue
        places = np.vstack([places, centre])
        kept.append(found)
        out.append(row(score, centre, angle, scale, coverage, precision, error))
        if len(out) >= MAX_RESULTS:
            report['truncated'] = True
            break
    out = _one_size(out, model, sheet)
    # Os quase iguais só onde não há achado, e no tamanho em que a planta usa o símbolo.
    sizes = [m['scale'] for m in out]
    for score, centre, angle, scale, coverage, precision, error, found in almost:
        if not (CLOSE_SCALES[0] <= scale <= CLOSE_SCALES[1] or any(abs(scale/s-1) <= .05 for s in sizes)):
            conflicts.append(centre)
            continue
        score = judge(score, centre, angle, scale, found, NEAR_SCORE)
        if score is None:
            conflicts.append(centre)
            continue
        places = np.vstack([places, centre])
        kept.append(found)
        near_out.append(dict(row(score, centre, angle, scale, coverage, precision, error), near=True))
        if len(near_out) >= MAX_RESULTS:
            break
    for centre in conflicts:
        near = np.vstack([places, reported])
        if not len(near) or np.hypot(*(near-centre).T).min() >= radius:
            reported = np.vstack([reported, centre])
    report['rejected_by_context'] = len(reported)
    report['quase'] = near_out
    return out


def _one_size(found, model, sheet):
    """O símbolo tem um tamanho por desenho: o da amostra ou, na legenda, o mais comum dos outros."""
    near = [m for m in found if CLOSE_SCALES[0] <= m['scale'] <= CLOSE_SCALES[1]]
    far = sorted((m for m in found if not CLOSE_SCALES[0] <= m['scale'] <= CLOSE_SCALES[1]), key=lambda m: m['scale'])
    if not far:
        return near
    groups = [[far[0]]]
    for m in far[1:]:
        if m['scale'] > groups[-1][-1]['scale']*1.05:
            groups.append([])
        groups[-1].append(m)
    common = max(groups, key=lambda g: (len(g), sum(m['score'] for m in g)))
    copies = sum(sheet is not model.sheet or math.hypot(m['x']*sheet.width-model.centre[0], m['y']*sheet.height-model.centre[1]) > 1
                 for m in near)
    return sorted(near+common, key=lambda m: -m['score']) if len(common) > copies else near
