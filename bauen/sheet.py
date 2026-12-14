"""Leitura vetorial de uma página do PDF, pronta para comparar símbolos.

Cada traço vira uma primitiva (segmento ou arco) na posição em que a página é
exibida. Traços repetidos, diagonais internas de preenchimento e conteúdo fora do
recorte visível saem aqui: o mesmo símbolo tem as mesmas primitivas, seja qual for
a forma como o CAD gravou o PDF. A leitura fica em cache por arquivo e página.
"""
from collections import OrderedDict
from pathlib import Path
import threading

import fitz
import numpy as np

# Pontos de uma curva de Bézier cúbica em nove parâmetros igualmente espaçados.
_T = np.linspace(0, 1, 9)
BEZIER = np.stack([(1-_T)**3, 3*_T*(1-_T)**2, 3*_T**2*(1-_T), _T**3], axis=1)
QUANTUM = .02              # Diferença máxima, em pontos, entre traços repetidos.
MAX_CURVE = 55.            # Curvas maiores são arquitetura, não símbolo.
MIN_LENGTH = .12
CACHE_PRIMITIVES = 900_000
_MIX = np.array([0x9E3779B97F4A7C15, 0xC2B2AE3D27D4EB4F, 0x165667B19E3779F9, 0xD6E8FEB86659FD93,
                 0xA0761D6478BD642F, 0xE7037ED1A0B428DB, 0x8EBC6AF09C88C6E3, 0x589965CC75374CC3], dtype=np.uint64)


def _digest(columns):
    """Identificador de 64 bits por linha de inteiros; substitui um np.unique por eixo, bem mais lento."""
    out = np.zeros(len(columns[0]), np.uint64)
    for value, factor in zip(columns, _MIX):
        out = (out ^ (value.astype(np.int64).astype(np.uint64) * factor)) * _MIX[1]
        out ^= out >> np.uint64(29)
    return out


class Grid:
    """Índice espacial por células; responde quais pontos ficam perto de cada consulta."""

    def __init__(self, points, cell):
        self.cell = cell
        self.points = points
        if len(points):
            index = np.floor(points / cell).astype(np.int64)
            self.low = index.min(axis=0)
            self.columns = int(index[:, 0].max() - self.low[0]) + 3
            code = (index[:, 1] - self.low[1]) * self.columns + index[:, 0] - self.low[0] + 1
            self.order = np.argsort(code, kind='stable')
            self.code = code[self.order]
            self.rows = int(index[:, 1].max() - self.low[1]) + 1

    def pairs(self, query, radius):
        """Pares (consulta, ponto) com |dx| e |dy| até ``radius``."""
        empty = np.empty(0, np.int64)
        if not len(self.points) or not len(query):
            return empty, empty
        radius = np.broadcast_to(np.asarray(radius, float), (len(query),))
        low = np.floor((query - radius[:, None]) / self.cell).astype(np.int64) - self.low
        high = np.floor((query + radius[:, None]) / self.cell).astype(np.int64) - self.low
        left = np.clip(low[:, 0], -1, self.columns - 2) + 1
        right = np.clip(high[:, 0], -1, self.columns - 2) + 1
        owners, starts, sizes = [], [], []
        for step in range(int((high[:, 1] - low[:, 1]).max()) + 1):
            row = low[:, 1] + step
            valid = np.flatnonzero((row <= high[:, 1]) & (row >= 0) & (row < self.rows))
            if not len(valid):
                continue
            first = np.searchsorted(self.code, row[valid] * self.columns + left[valid], 'left')
            last = np.searchsorted(self.code, row[valid] * self.columns + right[valid], 'right')
            some = last > first
            owners.append(valid[some]); starts.append(first[some]); sizes.append((last - first)[some])
        if not owners:
            return empty, empty
        owner, start, size = (np.concatenate(v) for v in (owners, starts, sizes))
        if not len(owner):
            return empty, empty
        queries = np.repeat(owner, size)
        offset = np.arange(len(queries)) - np.repeat(np.cumsum(size) - size, size)
        found = self.order[np.repeat(start, size) + offset]
        near = (np.abs(self.points[found] - query[queries]) <= radius[queries, None]).all(axis=1)
        return queries[near], found[near]


def components(size, a, b):
    """Rótulo do grupo ligado de cada elemento, dadas as ligações a[i]—b[i]."""
    label = np.arange(size)
    while len(a):
        low = np.minimum(label[a], label[b])
        before = label.copy()
        np.minimum.at(label, label[a], low)
        np.minimum.at(label, label[b], low)
        while True:
            jump = label[label]
            if np.array_equal(jump, label):
                break
            label = jump
        if np.array_equal(before, label):
            break
    return label


def _visible(colour, opacity):
    """Branco e transparente não desenham traço."""
    return colour is not None and len(colour) == 3 and (1 if opacity is None else opacity) > 0 and min(colour) < .96


class Sheet:
    """Primitivas de uma página em vetores numpy. Só leitura depois de criada."""

    def __init__(self, page):
        self.width, self.height = page.rect.width, page.rect.height
        self.images = [tuple(fitz.Rect(info['bbox']) * page.rotation_matrix) for info in page.get_image_info()]
        self.lock = threading.RLock()
        self.extra = {}                        # Derivados calculados sob demanda.
        self._strokes(page)
        self._words(page)

    def __len__(self):
        return len(self.kind)

    def _strokes(self, page):
        line, line_path, curve, curve_path = [], [], [], []
        line_loop, curve_loop, loops = [], [], 0
        fills, strokes, scissors = [], [], []
        palette, clips = {}, {}
        everything = (-1e9, -1e9, 1e9, 1e9)

        def colour(value):
            return palette.setdefault(tuple(round(float(v), 3) for v in value), len(palette))

        for d in page.get_cdrawings(extended=True):
            kind, level = d['type'], d.get('level', 0)
            if kind in ('clip', 'group'):
                clips[level] = d.get('scissor') if kind == 'clip' else clips.get(level - 1)
                continue
            fill = d.get('fill') if _visible(d.get('fill'), d.get('fill_opacity')) else None
            stroke = d.get('color') if _visible(d.get('color'), d.get('stroke_opacity')) else None
            if fill is None and stroke is None:
                continue
            if fill == stroke and (len(d['items']) > 2 or d['items'][0][0] in ('re', 'qu')):
                stroke = None                  # Contorno da cor do preenchimento não desenha traço próprio.
            path = len(fills)
            before = len(line_path)
            first = last = None
            whole = True
            loops += 1
            for item in d['items']:
                name = item[0]
                if name == 'l' or name == 'c':
                    start, end = item[1], item[-1]
                    if first is None:
                        first = start
                    elif abs(start[0] - last[0]) + abs(start[1] - last[1]) > .02:
                        whole = False
                        loops += 1
                    last = end
                    if name == 'l':
                        line.append(start + end); line_path.append(path); line_loop.append(loops)
                    else:
                        curve.append(start + item[2] + item[3] + end); curve_path.append(path); curve_loop.append(loops)
                    continue
                whole = False
                loops += 1
                if name == 're':
                    x0, y0, x1, y1 = item[1]
                    corner = ((x0, y0), (x1, y0), (x1, y1), (x0, y1))
                elif name == 'qu':
                    ul, ur, ll, lr = item[1]
                    corner = (ul, ur, lr, ll)
                else:
                    continue
                for a, b in zip(corner, corner[1:] + corner[:1]):
                    line.append(tuple(a) + tuple(b)); line_path.append(path); line_loop.append(loops)
            if whole and first is not None and (fill is not None or d.get('closePath')) \
                    and abs(last[0] - first[0]) + abs(last[1] - first[1]) > .02:
                line.append(tuple(last) + tuple(first)); line_path.append(path); line_loop.append(loops)
            if len(line_path) == before and (not curve_path or curve_path[-1] != path):
                continue
            fills.append(-1 if fill is None else colour(fill))
            strokes.append(-1 if stroke is None else colour(stroke))
            scissors.append(clips.get(level - 1) or everything)
        self.paths = len(fills)
        self.palette = np.array(list(palette) or [(0, 0, 0)], float)
        matrix = page.rotation_matrix

        def shown(values, points):
            p = np.array(values, float).reshape(-1, points, 2)
            return np.stack([p[..., 0]*matrix.a + p[..., 1]*matrix.c + matrix.e,
                             p[..., 0]*matrix.b + p[..., 1]*matrix.d + matrix.f], axis=-1)

        ends = shown(line, 2)
        third = (ends[:, 1:] - ends[:, :1]) / 3
        control = np.concatenate([np.concatenate([ends[:, :1], ends[:, :1]+third, ends[:, :1]+2*third, ends[:, 1:]], axis=1),
                                  shown(curve, 4)])
        path, loop = np.array(line_path + curve_path, np.int64), np.array(line_loop + curve_loop, np.int64)
        curved = np.zeros(len(path), bool)
        curved[len(line_path):] = True
        limits = np.array([fitz.Rect(s) * matrix for s in scissors], float).reshape(-1, 4)
        # Curvas sem flecha são segmentos gravados como Bézier.
        points = np.einsum('tk,nkd->ntd', BEZIER, control)
        chord = points[:, 8] - points[:, 0]
        size = np.hypot(*chord.T)
        relative = points - points[:, :1]
        bow = np.abs(relative[..., 0]*chord[:, None, 1] - relative[..., 1]*chord[:, None, 0]).max(axis=1) / np.maximum(size, 1e-9)
        steps = np.hypot(*np.moveaxis(np.diff(points, axis=1), -1, 0)).sum(axis=1)
        curved &= (bow > np.maximum(.02, size*.01)) | (steps > size*1.02)
        length = np.where(curved, steps, size)
        low, high = points.min(axis=1), points.max(axis=1)
        clip = limits[path] if len(path) else np.empty((0, 4))
        keep = (np.isfinite(points).all(axis=(1, 2)) & (length >= MIN_LENGTH)
                & (~curved | ((high - low).max(axis=1) <= MAX_CURVE))
                & (low[:, 0] <= clip[:, 2]) & (high[:, 0] >= clip[:, 0])
                & (low[:, 1] <= clip[:, 3]) & (high[:, 1] >= clip[:, 1])
                & (low[:, 0] <= self.width) & (high[:, 0] >= 0) & (low[:, 1] <= self.height) & (high[:, 1] >= 0))
        points, length, path, curved, loop = points[keep], length[keep], path[keep], curved[keep], loop[keep]
        fill = np.array(fills, np.int64)[path] if len(path) else path
        stroke = np.array(strokes, np.int64)[path] if len(path) else path
        # Um caminho preenchido e contornado com cores diferentes gera dois traços.
        has_fill, has_stroke = fill >= 0, stroke >= 0
        self._areas(points[has_fill], loop[has_fill], fill[has_fill])
        row = np.concatenate([np.flatnonzero(has_fill), np.flatnonzero(has_stroke)])
        tone = np.concatenate([fill[has_fill], stroke[has_stroke]])
        area = np.zeros(len(row), bool)
        area[:int(has_fill.sum())] = True
        ends = np.round(points[row][:, [0, 4, 8]] / QUANTUM).astype(np.int64) if len(row) else np.empty((0, 3, 2), np.int64)
        swap = (ends[:, 0, 0] > ends[:, 2, 0]) | ((ends[:, 0, 0] == ends[:, 2, 0]) & (ends[:, 0, 1] > ends[:, 2, 1]))
        ends[swap] = ends[swap][:, ::-1]
        key = _digest([curved[row].astype(np.int64)*4096 + tone, ends[:, 0, 0], ends[:, 0, 1], ends[:, 1, 0],
                       ends[:, 1, 1], ends[:, 2, 0], ends[:, 2, 1]])
        key, chosen, group = np.unique(key, return_index=True, return_inverse=True)
        count = len(key)
        stroked = np.zeros(count, bool)
        stroked[group[~area]] = True
        filled = np.zeros(count, bool)
        filled[group[area]] = True
        # Aresta comum a dois preenchimentos é emenda de triângulos ou fatias, não desenho.
        # O mesmo polígono pintado duas vezes conta uma só vez.
        if area.any():
            rows, owner = group[area], path[row[area]]
            polygon = np.zeros(self.paths, np.uint64)
            np.add.at(polygon, owner, key[rows] * _MIX[2])
            _, first_path = np.unique(polygon, return_index=True)
            unique = np.zeros(self.paths, bool)
            unique[first_path] = True
            times = np.bincount(rows[unique[owner]], minlength=count)
            seam = (times >= 2) & ~stroked
        else:
            seam = np.zeros(count, bool)
        source = row[chosen]
        self._store(points[source], length[source], curved[source], tone[chosen], filled, ~seam)
        self._merge_hatch(stroked[~seam])

    def _areas(self, points, loop, tone):
        """Manchas pintadas: centro, tamanho, cor e área de cada contorno preenchido."""
        loop, start, loop_of = np.unique(loop, return_index=True, return_inverse=True)
        low, high = np.full((len(loop), 2), np.inf), np.full((len(loop), 2), -np.inf)
        np.minimum.at(low, loop_of, points.min(axis=1))
        np.maximum.at(high, loop_of, points.max(axis=1))
        relative = points - low[loop_of][:, None]
        a, b = relative[:, :-1], relative[:, 1:]
        area = np.abs(np.bincount(loop_of, (a[..., 0]*b[..., 1] - a[..., 1]*b[..., 0]).sum(axis=1)/2, len(loop)))
        keep = area > .05
        self.patch_middle, self.patch_half = ((low+high)/2)[keep], ((high-low)/2)[keep]
        self.patch_tone, self.patch_area = tone[start][keep], area[keep]

    def _store(self, points, length, curved, tone, filled, keep):
        self.points = points[keep].astype(np.float32)      # Nove pontos ao longo do traço.
        self.length = length[keep]
        self.kind = curved[keep]                            # True: arco. False: segmento.
        self.tone = tone[keep]
        self.filled = filled[keep]
        low, high = self.points.min(axis=1), self.points.max(axis=1)
        self.middle = ((low + high) / 2).astype(float)
        self.low, self.high = low, high

    def _merge_hatch(self, stroked):
        """Fatias de um preenchimento já contornado não são traços; só marcam o contorno como cheio."""
        small = np.flatnonzero(self.filled & ~stroked & (self.length < 1.2))
        if not len(small) or not stroked.any():
            return
        outline = np.flatnonzero(stroked & (self.length < 80))
        spread = self.points[outline].reshape(-1, 2).astype(float)
        owner = np.repeat(outline, 9)
        ends = np.stack([self.points[small][:, 0], self.points[small][:, 8]], axis=1).reshape(-1, 2).astype(float)
        step = np.maximum(.30, self.length[small].repeat(2)*.5)
        query, found = Grid(spread, 1.).pairs(ends, step)
        same = self.tone[owner[found]] == self.tone[small[query // 2]]
        query, found = query[same], found[same]
        touched = np.zeros((len(small), 2), bool)
        touched[query // 2, query % 2] = True
        covered = touched.all(axis=1)
        if not covered.any():
            return
        self.filled[owner[found[covered[query // 2]]]] = True
        keep = np.ones(len(self.kind), bool)
        keep[small[covered]] = False
        self._store(self.points, self.length, self.kind, self.tone, self.filled, keep)

    def _words(self, page):
        self.words = []
        for word in page.get_text('words'):
            rect = fitz.Rect(word[:4]) * page.rotation_matrix
            self.words.append(dict(text=word[4], x=(rect.x0+rect.x1)/2, y=(rect.y0+rect.y1)/2,
                                   w=rect.width, h=rect.height, line=word[5:7]))
        self.word_grid = Grid(np.array([(w['x'], w['y']) for w in self.words], float).reshape(-1, 2), 12.)

    def words_within(self, low, high):
        low, high = np.asarray(low, float), np.asarray(high, float)
        centre, half = (low + high) / 2, (high - low) / 2
        _, found = self.word_grid.pairs(centre[None], float(half.max()))
        return [self.words[i] for i in sorted(found)
                if abs(self.words[i]['x']-centre[0]) <= half[0] and abs(self.words[i]['y']-centre[1]) <= half[1]]


_cache = OrderedDict()
_cache_lock = threading.Lock()


def open_sheet(path, page_number, sha=None):
    """Página lida, do cache quando o arquivo é o mesmo. ``sha`` evita consultar o disco."""
    path = Path(path)
    if sha is None:
        stamp = path.stat()
        sha = (str(path.resolve()), stamp.st_mtime_ns, stamp.st_size)
    key = (sha, page_number)
    with _cache_lock:
        if key in _cache:
            _cache.move_to_end(key)
            return _cache[key]
    with fitz.open(path) as document:
        if type(page_number) != int or not 0 <= page_number < len(document):
            raise ValueError('Página fora do arquivo.')
        sheet = Sheet(document[page_number])
    sheet.path, sheet.page, sheet.key = path, page_number, key
    with _cache_lock:
        _cache[key] = sheet
        _cache.move_to_end(key)
        while len(_cache) > 1 and sum(len(s) for s in _cache.values()) > CACHE_PRIMITIVES:
            _cache.popitem(last=False)
    return sheet


def clear_cache():
    with _cache_lock:
        _cache.clear()
