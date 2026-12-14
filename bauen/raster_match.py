"""Busca por imagem, só para o que não tem traço vetorial: folha escaneada ou figura embutida.

A folha é desenhada uma vez, separada em tinta e papel (binarização) e comparada em
blocos, numa pirâmide de resoluções: a correlação cruzada normalizada (NCC) percorre a
imagem reduzida, e só os candidatos passam para a metade e para a resolução cheia.
"""
from concurrent.futures import ThreadPoolExecutor
import math
import os
from pathlib import Path
import threading

import cv2
import fitz
import numpy as np

from .signature import Matches, page_box, valid_score
from .tasks import progress

ENGINE = 'raster-v1'
SIDE = 28                      # Menor lado do símbolo, em pixels, na resolução cheia.
REDUCED = 7                    # O mesmo lado na imagem reduzida.
TILE = 1600                    # Bloco comparado por vez.
BAND = 40_000_000              # Pixels coloridos desenhados por vez.
MAX_PIXELS = 64_000_000        # Folha em tons de cinza guardada na memória.
TINT = 4                       # A cor é guardada em resolução quatro vezes menor.
MAX_RESULTS = 3000
TURNS = (0, 90, 180, 270)
SCALES = (1., .9, 1.1)
COARSE, MIDDLE = .42, .30      # Folga da NCC nas imagens reduzidas em relação à sensibilidade pedida.
BLUR = .5                      # Desfoque antes de reduzir, em pixels da imagem reduzida.
SAME_TONE = .95
SAME_LEVEL = 60                # Diferença de tom tolerada; acima dela, o peso do desenho decide.
SAME_WEIGHT = .6
FAINT = 30                     # Contraste mínimo, com o papel, de um traço claro.
LEAST_INK = .6                 # Traço fino muda de espessura entre a folha escaneada e a desenhada.
WORKERS = max(1, min(4, (os.cpu_count() or 2)-1))
_thick = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))


def _native(page):
    """Pixels por ponto da imagem que cobre a folha; zero quando a folha é desenhada em vetor."""
    whole = page.rect.get_area()
    images = [(i['width']*i['height'], fitz.Rect(i['bbox']).get_area()) for i in page.get_image_info()]
    large = [(pixels, area) for pixels, area in images if area >= .02*whole]
    if sum(area for _, area in large) < .5*whole:
        return 0.
    return math.sqrt(max(pixels/area for pixels, area in large))


class _Page:
    """Folha, ou só os quadros ``areas`` dela, em tons de cinza e com a cor em resolução menor."""

    def __init__(self, path, number, zoom, areas=None):
        with fitz.open(path) as document:
            page = document[number]
            self.width, self.height = page.rect.width, page.rect.height
            frames = areas or [(0, 0, self.width, self.height)]
            native = 0 if areas else _native(page)
            self.scanned = native > 0              # A imagem escaneada não tem mais detalhe do que ela mesma.
            limit = math.sqrt(MAX_PIXELS/sum((x1-x0)*(y1-y0) for x0, y0, x1, y1 in frames))
            self.zoom = float(min(limit, np.clip(native, 1.6, 6.) if native else zoom))
            drawing = page.get_displaylist()
            self.parts = [self._draw(drawing, *frame) for frame in frames]
        # Papel: a cor dos trechos mais claros, mesmo quando o quadro é quase todo tinta.
        self.paper = np.percentile(np.concatenate([p[3][::4, ::4].reshape(-1, 3) if areas is None else p[3].reshape(-1, 3)
                                                   for p in self.parts]), 90, axis=0)
        self.white = int(self.paper.min())

    def _draw(self, drawing, x0, y0, x1, y1):
        left, top = int(max(0, x0)*self.zoom), int(max(0, y0)*self.zoom)
        right, bottom = math.ceil(min(self.width, x1)*self.zoom), math.ceil(min(self.height, y1)*self.zoom)
        dark = np.full((bottom-top, right-left), 255, np.uint8)
        tint = np.full((math.ceil(dark.shape[0]/TINT), math.ceil(dark.shape[1]/TINT), 3), 255, np.uint8)
        step = max(16*TINT, int(BAND/max(1, right-left))//TINT*TINT)
        for start in range(top, bottom, step):
            progress(12+int(14*(start-top)/(bottom-top)), 'Preparando a imagem da planta…')
            pix = drawing.get_pixmap(matrix=fitz.Matrix(self.zoom, self.zoom), alpha=False,
                                     clip=fitz.Rect(left, start, right, min(bottom, start+step))*(1/self.zoom))
            image = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, 3)
            y, x = max(0, pix.y-top), max(0, pix.x-left)
            image = image[:dark.shape[0]-y, :dark.shape[1]-x]
            # O canal mais escuro também enxerga traços claros e coloridos, como amarelo e ciano.
            red, green, blue = cv2.split(image)
            dark[y:y+image.shape[0], x:x+image.shape[1]] = cv2.min(cv2.min(red, green), blue)
            small = cv2.resize(image, (math.ceil(image.shape[1]/TINT), math.ceil(image.shape[0]/TINT)), interpolation=cv2.INTER_AREA)
            place = tint[y//TINT:y//TINT+small.shape[0], x//TINT:x//TINT+small.shape[1]]
            place[:] = small[:place.shape[0], :place.shape[1]]
        return left, top, dark, tint

    def crop(self, part, x0, y0, x1, y1, zoom):
        """Trecho em tons de cinza na escala pedida e a posição do canto dele, em pontos."""
        left, top, dark, _ = self.parts[part]
        a, b = max(0, int(y0*self.zoom)-top), min(dark.shape[0], math.ceil(y1*self.zoom)-top)
        c, d = max(0, int(x0*self.zoom)-left), min(dark.shape[1], math.ceil(x1*self.zoom)-left)
        piece, ratio = dark[a:b, c:d], zoom/self.zoom
        if piece.size and abs(ratio-1) > 1e-6:
            size = (max(1, round(piece.shape[1]*ratio)), max(1, round(piece.shape[0]*ratio)))
            piece = cv2.resize(piece, size, interpolation=cv2.INTER_AREA if ratio < 1 else cv2.INTER_LINEAR)
        return piece, (left+c)/self.zoom, (top+a)/self.zoom

    def tone(self, part, x0, y0, x1, y1):
        """Cor da tinta de um trecho: o quanto cada canal escurece o papel, sem o efeito da espessura."""
        left, top, _, tint = self.parts[part]
        piece = tint[max(0, int((y0*self.zoom-top)/TINT)):math.ceil((y1*self.zoom-top)/TINT),
                     max(0, int((x0*self.zoom-left)/TINT)):math.ceil((x1*self.zoom-left)/TINT)]
        lost = np.maximum(0, self.paper-piece.reshape(-1, 3).astype(np.float32))
        lost = lost[lost.max(axis=1, initial=0) > 14].sum(axis=0)
        size = float(np.linalg.norm(lost))
        return lost/size if size else None


_last = {}
_lock = threading.Lock()


def _open(path, number, zoom, areas=None):
    """Última folha preparada, reaproveitada enquanto a escala servir."""
    stamp = Path(path).stat()
    key = (str(Path(path).resolve()), stamp.st_mtime_ns, stamp.st_size, number, str(areas))
    with _lock:
        page = _last.get(key)
        if page is None or not page.scanned and not .99 <= page.zoom/zoom <= 1.6:
            _last.clear()
            page = _last[key] = _Page(path, number, zoom, areas)
        return page


def clear_cache():
    with _lock:
        _last.clear()


def _ink(dark, threshold):
    return cv2.threshold(dark, threshold, 1, cv2.THRESH_BINARY_INV)[1]


def _soft(image):
    return cv2.GaussianBlur(image.astype(np.float32), (3, 3), .8)


def _shade(dark, paper):
    """Escurecimento de cada pixel, de 0 a 1. Não muda com o pixel em que um traço fino cai, ao contrário da tinta binária."""
    return cv2.subtract(np.full_like(dark, paper), dark).astype(np.float32)/255


def _shrink(shade, factor, size):
    """Reduz a imagem; o desfoque antes da redução evita serrilhado nos traços finos."""
    if factor > 1:
        shade = cv2.GaussianBlur(shade, (0, 0), BLUR*factor, borderType=cv2.BORDER_CONSTANT)
    return cv2.resize(shade, size, interpolation=cv2.INTER_AREA)


def _weight(dark, paper):
    """Escurecimento total do trecho: igual para o mesmo desenho em qualquer resolução."""
    return float(cv2.subtract(np.full_like(dark, paper), dark).sum())


def _cut(dark):
    """Corte entre tinta e papel (Otsu), medido na própria amostra.

    Quando o símbolo mistura uma parte cheia com traços claros, o corte desce até os
    traços claros: só a parte cheia não identifica o símbolo.
    """
    cut = float(np.clip(cv2.threshold(dark, 0, 255, cv2.THRESH_BINARY+cv2.THRESH_OTSU)[0], 90, 228))
    strong = _ink(dark, cut)
    away = dark[cv2.dilate(strong, _thick) == 0]       # Longe do contorno borrado da parte escura.
    if away.size > 30:
        light = float(np.clip(cv2.threshold(away.reshape(1, -1), 0, 255, cv2.THRESH_BINARY+cv2.THRESH_OTSU)[0], 90, 228))
        faint = away <= light
        if light > cut and faint.sum() >= .06*strong.sum() and not faint.all() and away[~faint].mean()-away[faint].mean() >= FAINT:
            return light
    return cut


def _sample(page, low, high, zoom):
    """Recorte do símbolo: tinta, tons, corte entre tinta e papel, tom e peso da tinta e quadro do desenho em pontos."""
    dark, left, top = page.crop(0, *low, *high, zoom)
    threshold = _cut(dark)
    ink = _ink(dark, threshold)
    contrast = dark[ink == 0].mean()-dark[ink > 0].mean() if ink.any() and not ink.all() else 0
    if contrast < FAINT:
        raise ValueError('Amostra quase vazia. Inclua os traços do símbolo.' if contrast < FAINT/2 else
                         'O símbolo está claro demais nesta imagem. Selecione outro exemplar, mais nítido.')
    # Linha que atravessa o retângulo e mancha cortada na borda não pertencem ao símbolo.
    count, label, _, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
    edge = np.zeros(count, bool)
    edge[np.unique(np.concatenate([label[0], label[-1], label[:, 0], label[:, -1]]))] = True
    edge[0] = False
    inner = ink.copy()
    inner[edge[label]] = 0
    if inner.sum() >= .6*ink.sum():
        ink = inner
    if ink.sum() < 18:
        raise ValueError('Amostra quase vazia. Inclua os traços do símbolo.')
    rows, columns = np.flatnonzero(ink.any(axis=1)), np.flatnonzero(ink.any(axis=0))
    y0, y1, x0, x1 = rows[0], rows[-1]+1, columns[0], columns[-1]+1
    frame = (left+x0/zoom, top+y0/zoom, left+x1/zoom, top+y1/zoom)
    level = float(np.median(dark[ink > 0])), _weight(dark[y0:y1, x0:x1], page.white)
    tones = _shade(dark, page.white)*cv2.dilate(ink, _thick)
    ink, tones = (cv2.copyMakeBorder(v[y0:y1, x0:x1], 2, 2, 2, 2, cv2.BORDER_CONSTANT, value=0) for v in (ink, tones))
    return ink, tones, threshold, level, frame


def _templates(ink, tones, factor):
    """Amostra em cada giro e tamanho, sem repetir versões iguais de desenhos simétricos."""
    out = []
    for scale in SCALES:
        size = (max(3, round(ink.shape[1]*scale)), max(3, round(ink.shape[0]*scale)))
        grow = cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR
        sized = ink if scale == 1 else (cv2.resize(ink.astype(np.float32), size, interpolation=grow) > .42).astype(np.uint8)
        shade = tones if scale == 1 else cv2.resize(tones, size, interpolation=grow)
        if min(sized.shape) < 10:
            continue
        kept = []
        for angle in TURNS:
            turned = np.ascontiguousarray(np.rot90(sized, -(angle//90)))
            soft = _soft(turned)
            if any(k.shape == soft.shape and np.corrcoef(k.ravel(), soft.ravel())[0, 1] > .97 for k in kept):
                continue
            kept.append(soft)
            turned_shade, levels = np.ascontiguousarray(np.rot90(shade, -(angle//90))), []
            for f in (factor, max(1, round(factor/2))):
                small = _shrink(turned_shade, f, (max(4, round(soft.shape[1]/f)), max(4, round(soft.shape[0]/f))))
                small = small-small.mean()
                levels.append(small/max(1e-6, float(np.linalg.norm(small))))
            out.append(dict(ink=turned, tones=_soft(turned_shade), thick=cv2.dilate(turned, _thick), small=levels[0], middle=levels[1],
                            angle=angle, scale=scale, mass=int(turned.sum())))
    return out


class _Reduced:
    """Imagem reduzida com a normalização da NCC calculada uma vez por tamanho de modelo."""

    def __init__(self, shade, factor):
        size = (max(1, round(shade.shape[1]/factor)), max(1, round(shade.shape[0]/factor)))
        self.image = _shrink(shade, factor, size)
        self.square = self.image*self.image
        self.ratio = (shade.shape[0]/size[1], shade.shape[1]/size[0])
        self.spread = {}

    def similar(self, template):
        """NCC em todas as posições."""
        height, width = template.shape
        rows, columns = self.image.shape[0]-height+1, self.image.shape[1]-width+1
        if rows < 1 or columns < 1:
            return None
        if template.shape not in self.spread:
            mean, square = (cv2.boxFilter(v, -1, (width, height), anchor=(0, 0), borderType=cv2.BORDER_CONSTANT)[:rows, :columns]
                            for v in (self.image, self.square))
            self.spread[template.shape] = np.sqrt(np.maximum(square-mean*mean, 1e-4)*(height*width))
        return cv2.matchTemplate(self.image, template, cv2.TM_CCORR)/self.spread[template.shape]

    def around(self, template, ys, xs):
        """NCC só em volta das posições dadas (resolução cheia): valor e posição do melhor encaixe."""
        height, width = template.shape
        windows = np.lib.stride_tricks.sliding_window_view(self.image, template.shape)
        rows, columns = np.round(ys/self.ratio[0]).astype(int), np.round(xs/self.ratio[1]).astype(int)
        best, top, left = np.full(len(ys), -1.), ys.copy(), xs.copy()
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                r, c = np.clip(rows+dy, 0, windows.shape[0]-1), np.clip(columns+dx, 0, windows.shape[1]-1)
                values = windows[r, c].reshape(len(ys), -1)
                mean = values.mean(axis=1)
                spread = np.sqrt(np.maximum(np.einsum('ij,ij->i', values, values)-mean*mean*height*width, 1e-4*height*width))
                value = values @ template.ravel()/spread
                better = value > best
                best[better], top[better], left[better] = value[better], r[better]*self.ratio[0], c[better]*self.ratio[1]
        return best, top, left


def _whole(template, present):
    """Nenhuma parte do símbolo pode faltar: metade de um desenho não é o desenho."""
    height, width = template.shape
    ys, xs = np.linspace(0, height, 5, dtype=int), np.linspace(0, width, 5, dtype=int)
    for y0, y1 in zip(ys, ys[1:]):
        for x0, x1 in zip(xs, xs[1:]):
            expected = int(template[y0:y1, x0:x1].sum())
            if expected >= 6 and present[y0:y1, x0:x1].sum() < .62*expected:
                return False
    return True


def _match(dark, templates, factor, shade, paper, threshold, min_score):
    """Candidatos de um bloco: NCC na imagem reduzida e conferência na resolução cheia."""
    level, weight = shade
    ink = _ink(dark, threshold)
    lightest = min((t['mass'] for t in templates), default=0)
    if ink.sum() < max(18, lightest*LEAST_INK):
        return []
    thick, tones = cv2.dilate(ink, _thick), _shade(dark, paper)
    coarse, middle, reach = _Reduced(tones, factor), None, factor+1
    floor = max(.42, min_score-COARSE)
    amount = cv2.integral(ink)

    def mass(ys, xs, height, width, slack):
        a, b = np.clip(ys-slack, 0, ink.shape[0]), np.clip(ys+height+slack, 0, ink.shape[0])
        c, d = np.clip(xs-slack, 0, ink.shape[1]), np.clip(xs+width+slack, 0, ink.shape[1])
        return amount[b, d]-amount[a, d]-amount[b, c]+amount[a, c]

    out = []
    for t in templates:
        th, tw = t['ink'].shape
        sh, sw = t['small'].shape
        similar = coarse.similar(t['small'])
        if similar is None or ink.shape[0] < th or ink.shape[1] < tw:
            continue
        peak = cv2.dilate(similar, np.ones((max(3, sh//3*2+1), max(3, sw//3*2+1)), np.uint8))
        hit = np.flatnonzero((similar >= floor) & (similar >= peak-1e-6))
        ys, xs = np.divmod(hit, similar.shape[1])
        ys, xs = (ys*coarse.ratio[0]).astype(int), (xs*coarse.ratio[1]).astype(int)
        # Com tinta de menos ou de sobra no lugar não há como ser o símbolo.
        fits = (mass(ys, xs, th, tw, reach) >= t['mass']*LEAST_INK) & (mass(ys, xs, th, tw, -reach) <= t['mass']*2.2)
        if not fits.any():
            continue
        middle = middle or _Reduced(tones, max(1, round(factor/2)))
        value, ys, xs = middle.around(t['middle'], ys[fits], xs[fits])
        for k in np.argsort(-value)[:400]:
            if value[k] < min_score-MIDDLE:
                break
            y0, x0 = max(0, int(ys[k])-3), max(0, int(xs[k])-3)
            window = tones[y0:y0+th+7, x0:x0+tw+7]
            if window.shape[0] < th or window.shape[1] < tw:
                continue
            _, exact, _, (dx, dy) = cv2.minMaxLoc(cv2.matchTemplate(_soft(window), t['tones'], cv2.TM_CCOEFF_NORMED))
            y, x = y0+dy, x0+dx
            if not math.isfinite(exact) or exact < min_score-.22:
                continue
            here, near = ink[y:y+th, x:x+tw], thick[y:y+th, x:x+tw]
            present = t['ink'] & near
            coverage = float(present.sum())/t['mass']
            precision = float((here & t['thick']).sum())/max(1, int(here.sum()))
            # A cópia fiel cai em outros pixels e fica perto de 0,96: vira 100%.
            score = min(1., (.70*max(0., exact)+.20*coverage+.10*precision)/.97)
            if score < min_score or coverage < .80 or not _whole(t['ink'], present):
                continue
            place = dark[y:y+th, x:x+tw]
            if abs(float(np.median(place[here > 0]))-level) > SAME_LEVEL and \
                    not SAME_WEIGHT <= _weight(place, paper)/max(1., weight*t['scale']) <= 1/SAME_WEIGHT:
                continue                       # Mesmo desenho em cinza claro é fundo da arquitetura.
            out.append((x, y, tw, th, score, coverage, precision, t['angle'], t['scale']))
    return out


def _distinct(rows, size):
    """Supressão de não máximos: fica o melhor achado de cada lugar."""
    kept, places = [], np.empty((0, 2))
    for row in sorted(rows, key=lambda r: (-r[2], abs(r[6]-1), r[5])):
        if len(places) and np.hypot(*(places-row[:2]).T).min() < size*.45:
            continue
        kept.append(row)
        places = np.vstack([places, row[:2]])
    return kept


def find(source, box, target, min_score=.86, region=None, areas=None, publish=None):
    """Procura a amostra de ``source`` (arquivo, página) em ``target``.

    ``areas`` limita a busca a quadros da folha, em pontos; ``publish`` recebe os
    achados de cada bloco assim que ele termina.
    """
    min_score = valid_score(min_score)
    with fitz.open(source[0]) as document:
        page = document[source[1]]
        low, high = page_box(box, page.rect.width, page.rect.height)
        scanned = _native(page) > 0
    sides = high-low
    if sides.max() > 300:
        raise ValueError('Selecione somente um símbolo: a área ficou grande demais.')
    if sides.min() < 1.5:
        raise ValueError('Amostra muito pequena. Amplie a seleção ao redor do símbolo.')
    zoom = float(np.clip(SIDE/sides.min(), 1.6, 8.))
    # Na mesma folha escaneada, a amostra sai da imagem já preparada.
    sheet = _open(*target, zoom) if scanned and not areas and tuple(map(str, source)) == tuple(map(str, target)) else None
    limit = 8.
    for attempt in range(3):
        origin = sheet if sheet is not None and sheet.scanned else _Page(*source, zoom, [(*low, *high)])
        ink, tones, threshold, shade, frame = _sample(origin, low, high, zoom)
        # O retângulo do usuário tem folga: a escala final sai do tamanho real do desenho.
        fitted = float(np.clip(zoom*SIDE/max(4, min(ink.shape)-4), min(1.6, limit), limit))
        if attempt == 0 and fitted > zoom*1.15:
            zoom = fitted
            continue
        sheet = sheet or _open(*target, zoom, areas)
        if sheet.scanned or sheet.zoom >= zoom*.99:
            break
        zoom = limit = sheet.zoom              # Folha grande: compara na maior escala que cabe na memória.
    tone = origin.tone(0, *frame)
    factor = max(1, round((min(ink.shape)-4)/REDUCED))
    templates = _templates(ink, tones, factor)
    start, end = (0., 0.), (sheet.width, sheet.height)
    if region is not None:
        start, end = page_box(region, sheet.width, sheet.height)
    size = float(min(ink.shape)-4)/zoom
    step, margin = TILE/zoom, max(ink.shape)*max(SCALES)/zoom/2+2
    tiles = []
    for part, frame in enumerate(areas or [(0, 0, sheet.width, sheet.height)]):
        x0, y0, x1, y1 = max(start[0], frame[0]), max(start[1], frame[1]), min(end[0], frame[2]), min(end[1], frame[3])
        if x1-x0 < size*.8 or y1-y0 < size*.8:
            continue
        for y in np.arange(y0, y1, step):
            tiles += [(part, x, y, min(x1, x+step), min(y1, y+step)) for x in np.arange(x0, x1, step)]

    def compare(tile):
        part, x0, y0, x1, y1 = tile
        dark, left, top = sheet.crop(part, x0-margin, y0-margin, x1+margin, y1+margin, zoom)
        rows = []
        for x, y, w, h, *rest in _match(dark, templates, factor, shade, sheet.white, threshold, min_score) if dark.size else ():
            px, py = left+(x+w/2)/zoom, top+(y+h/2)/zoom
            if not (x0 <= px < x1 and y0 <= py < y1):
                continue
            here = sheet.tone(part, left+x/zoom, top+y/zoom, left+(x+w)/zoom, top+(y+h)/zoom)
            if tone is not None and here is not None and float(here @ tone) < SAME_TONE:
                continue                       # Mesmo desenho em outra cor é outro equipamento.
            rows.append((px, py, *rest, max(w, h)-4))
        return rows

    found = []
    with ThreadPoolExecutor(WORKERS, thread_name_prefix='bauen-imagem') as pool:
        try:
            for done, rows in enumerate(pool.map(compare, tiles), 1):
                before = len(found)
                found = _distinct(found+rows, size) if rows else found
                if publish and len(found) > before:
                    publish([_record(r, sheet, zoom) for r in found])
                progress(28+int(57*done/len(tiles)), f'Comparando a imagem · {done} de {len(tiles)} blocos…')
        except BaseException:                  # Cancelada: não espera os blocos que ainda não começaram.
            pool.shutdown(wait=True, cancel_futures=True)
            raise
    report = {'engine': ENGINE, 'tiles': len(tiles), 'pixels_per_pt': round(zoom, 2), 'truncated': len(found) > MAX_RESULTS}
    return Matches([_record(r, sheet, zoom) for r in found[:MAX_RESULTS]], report)


def _record(row, sheet, zoom):
    x, y, score, coverage, precision, angle, scale, side = row
    return {'x': round(x/sheet.width, 7), 'y': round(y/sheet.height, 7), 'score': round(float(score), 4),
            'coverage': round(coverage, 4), 'precision': round(precision, 4), 'angle': angle, 'scale': scale,
            'size_pt': round(side/zoom, 2), 'method': 'raster-ncc', 'engine': ENGINE}
