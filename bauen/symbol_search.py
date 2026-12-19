"""Entrada única da busca de símbolos iguais no PDF, em camadas.

1. Traços vetoriais: a assinatura do desenho (signature.py), sem comparar imagem.
2. Imagem (raster_match.py), só onde não há traço: folha escaneada, figura embutida
   na folha ou amostra sem traços suficientes para uma assinatura.

O resultado fica em cache por planta, símbolo e parâmetros. No DXF não há desenho a
comparar: a busca usa o bloco do CAD (cad_review.py).
"""
import hashlib
import json
import os
from pathlib import Path
import time

import numpy as np

from . import labels, raster_match, signature
from .sheet import Grid, components, open_sheet
from .signature import Matches, Model, derived, page_box, valid_score
from .tasks import progress

ENGINE = 'camadas-v1'
KEEP = 300                     # Buscas guardadas no cache.
NEAR = .47                     # Dois achados mais próximos do que esta parte do símbolo são o mesmo.
MAX_PICTURES = 4000
MANY = 200


def _version():
    """Muda quando o código da busca muda: resultado antigo não volta do cache."""
    here = Path(__file__).resolve().parent
    names = ('symbol_search.py', 'signature.py', 'sheet.py', 'raster_match.py')
    try:
        return hashlib.sha256(b''.join((here/name).read_bytes() for name in names)).hexdigest()
    except OSError:
        from . import __version__
        return __version__


VERSION = _version()


class _Saved:
    """Resultado guardado em um arquivo por busca, com descarte dos mais antigos."""

    def __init__(self, folder, source, box, target, min_score, region, scales=None, any_tone=False):
        rounded = [None if b is None else [round(float(b[k]), 6) for k in ('x', 'y', 'width', 'height')] for b in (box, region)]
        key = json.dumps([VERSION, source[1:], target[1:], min_score, rounded, *([scales, any_tone] if scales or any_tone else [])])
        self.path = Path(folder)/(hashlib.sha256(key.encode()).hexdigest()[:40]+'.json') if folder else None

    def load(self):
        if self.path is None:
            return None
        try:
            value = json.loads(self.path.read_text('utf8'))
            os.utime(self.path)
            return Matches(value['matches'], value['report'])
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def store(self, found):
        if self.path is None:
            return
        part = self.path.with_suffix(f'.{os.getpid()}.tmp')
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            part.write_text(json.dumps({'matches': list(found), 'report': found.report}), 'utf8')
            os.replace(part, self.path)
            files = sorted(self.path.parent.glob('*.json'), key=lambda f: f.stat().st_mtime, reverse=True)
            for old in files[KEEP:]:
                old.unlink(missing_ok=True)
        except OSError:                        # Sem cache a busca continua valendo.
            part.unlink(missing_ok=True)


def search(source, box, target, min_score=.86, region=None, cache=None, publish=None, scales=None, any_tone=False):
    """Ocorrências da amostra ``box`` de ``source`` em ``target``; cada um é (arquivo, sha256, página).

    ``cache`` é a pasta dos resultados guardados; ``publish`` recebe a lista de achados
    sempre que ela cresce. ``scales`` é a faixa de tamanhos, quando já se sabe qual é, e
    ``any_tone`` aceita o símbolo em um tom parecido. O relatório da busca vem em ``.report``.
    """
    start = time.perf_counter()
    min_score = valid_score(min_score)
    for area in (box, region):
        if area is not None:
            page_box(area, 1, 1)
    saved = _Saved(cache, source, box, target, min_score, region, scales, any_tone)
    found = saved.load()
    cached = found is not None
    if not cached:
        found = _layers(source, box, target, min_score, region, publish, scales, any_tone)
        saved.store(found)
    elif publish and found:
        publish(list(found))
    found.report.update(cached=cached, seconds=round(time.perf_counter()-start, 2))
    return found


def search_labelled(source, box, target, rules, category, min_score=.86, region=None, cache=None, publish=None):
    """Busca com a opção Símbolo + texto: a etiqueta ao lado confirma ou desempata cada achado.

    ``rules`` são as etiquetas cadastradas no projeto; ``category``, o equipamento procurado.
    """
    min_score = valid_score(min_score)
    loose = max(.65, round(min_score-labels.MARGIN, 4))
    above = lambda rows: [r for r in rows if r['score'] >= min_score]
    found = search(source, box, target, loose, region, cache, publish and (lambda rows: publish(above(rows))))
    origin = open_sheet(source[0], source[2], source[1])
    low, high = page_box(box, origin.width, origin.height)
    sample = labels.beside(origin.words, *(low+high)/2, float((high-low).max())/2)
    if sample is None:
        report = dict(found.report, label=None, warnings=[*found.report['warnings'],
                      'Não há etiqueta de texto ao lado da amostra: a busca considerou só o símbolo.'])
        return Matches(above(found), report)
    sheet = open_sheet(target[0], target[2], target[1])
    places = [(m['x']*sheet.width, m['y']*sheet.height, m['size_pt']/2) for m in found]
    out = labels.judge(found, places, sheet.words, sample, rules, category, min_score, (sheet.width, sheet.height))
    outcomes = [(m.get('label') or {}).get('outcome') for m in out]
    report = dict(found.report, label={'code': labels.clean(sample['text']), 'expected': labels.pattern(sample['text']),
                  'matched': outcomes.count('matched'), 'conflict': outcomes.count('conflict'), 'missing': outcomes.count(None)})
    return Matches(sorted(out, key=lambda m: -m['score']), report)


def _layers(source, box, target, min_score, region, publish, scales=None, any_tone=False):
    progress(10, 'Lendo os traços da planta…')
    goal = open_sheet(target[0], target[2], target[1])
    sheet = goal if source[1:] == target[1:] else open_sheet(source[0], source[2], source[1])
    model = Model(sheet, box)
    if any_tone:
        model.slack = signature.NEAR_TONE
    vector = signature.find(model, goal, min_score, region, scales) if len(goal) else None
    report = {'engine': ENGINE, 'layer': 'raster' if vector is None else 'vector', 'vector': len(vector or ()), 'raster': 0,
              'truncated': bool(vector is not None and vector.report['truncated']), 'warnings': [],
              'signature': model.signature if model.usable else None}
    if vector is not None:
        report['vector_search'] = {k: v for k, v in vector.report.items() if k not in ('signature', 'quase')}
        report['quase'] = vector.report.get('quase', [])   # Desenho completo com traço a mais: para conferir.
        if vector and publish:
            publish(list(vector))
        pictures = _pictures(goal, max(2*model.half))
        if not pictures:
            return Matches(vector, report)
    # Imagem que toma a folha é comparada inteira, para reaproveitar a folha já preparada.
    whole = vector is None or sum((x1-x0)*(y1-y0) for x0, y0, x1, y1 in pictures) >= .5*goal.width*goal.height
    kept = list(vector or ())

    def fresh(found):
        return kept + (_new(found, kept, model, goal) if vector is not None else list(found))

    try:
        found = raster_match.find((source[0], source[2]), box, (target[0], target[2]), min_score, region,
                                  None if whole else pictures, publish and (lambda rows: publish(fresh(rows))))
    except ValueError as exc:
        if vector is None:
            raise
        report['warnings'].append(f'As imagens da folha não foram comparadas. {exc}')
        return Matches(vector, report)
    out = fresh(found)
    if len(out)-len(kept) > MANY:
        report['warnings'].append('Muitos desenhos parecidos na imagem: se houver enganos, use uma amostra com mais detalhes ou aumente a sensibilidade.')
    report.update(layer='raster' if vector is None else 'both', raster=len(out)-len(kept), raster_search=found.report,
                  truncated=report['truncated'] or found.report['truncated'])
    return Matches(sorted(out, key=lambda m: -m['score']), report)


def _pictures(sheet, side):
    """Quadros da folha com imagem embutida onde o símbolo cabe; faixas vizinhas formam um quadro só."""
    frames = np.array(sheet.images, float).reshape(-1, 4)
    frames = np.stack([np.maximum(frames[:, 0], 0), np.maximum(frames[:, 1], 0),
                       np.minimum(frames[:, 2], sheet.width), np.minimum(frames[:, 3], sheet.height)], axis=1)
    frames = frames[(frames[:, 2] > frames[:, 0]) & (frames[:, 3] > frames[:, 1])]
    if len(frames) > MAX_PICTURES:
        return [(0., 0., sheet.width, sheet.height)]
    while len(frames) > 1:
        x0, y0, x1, y1 = frames.T
        touch = (x0[:, None] <= x1+1) & (x1[:, None] >= x0-1) & (y0[:, None] <= y1+1) & (y1[:, None] >= y0-1)
        label = components(len(frames), *np.nonzero(np.triu(touch, 1)))
        groups = np.unique(label)
        if len(groups) == len(frames):
            break
        frames = np.array([np.r_[frames[label == g][:, :2].min(axis=0), frames[label == g][:, 2:].max(axis=0)] for g in groups])
    return [tuple(float(v) for v in f) for f in frames if min(f[2]-f[0], f[3]-f[1]) >= 1.5*side]


def _new(found, kept, model, sheet):
    """Achados da imagem que a busca vetorial não viu nem recusou: onde há traço, o traço decide."""
    if not found:
        return []
    places = np.array([(m['x']*sheet.width, m['y']*sheet.height) for m in found])
    size = np.array([m['scale'] for m in found])*float(2*model.half.min())
    free = np.ones(len(found), bool)
    if kept:
        vector = np.array([(m['x']*sheet.width, m['y']*sheet.height) for m in kept])
        near = np.hypot(*(places[:, None]-vector[None]).transpose(2, 0, 1)).min(axis=1)
        free &= near >= np.maximum(3.5, NEAR*size)
    if len(sheet):
        same = signature._tone_table(model, sheet)[np.unique(model.tone)].any(axis=0)[sheet.tone]
        short = same & (sheet.length <= model.diagonal*1.8)
        q, f = derived(sheet, 'middles', lambda s: Grid(s.middle, 8.)).pairs(places, float(model.half.max())*1.1)
        ink = np.bincount(q, weights=np.where(short[f], sheet.length[f], 0), minlength=len(found))
        free &= ink < .3*model.length.sum()
    return [m for m, ok in zip(found, free) if ok]
