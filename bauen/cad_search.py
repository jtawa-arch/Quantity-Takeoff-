"""Busca de blocos iguais no DXF: nome e atributos do bloco, sem comparar imagem.

A leitura do arquivo fica em cache por conteúdo (SHA-256): visibilidade e tamanho de
cada inserção, nome verdadeiro e resumo do desenho de cada bloco, e os textos da
planta: palavras que servem de etiqueta (opção Símbolo + texto) e linhas inteiras (legenda).
"""
from collections import Counter, OrderedDict
import hashlib
import json
import math
import os
from pathlib import Path
import re
import threading

import ezdxf
from ezdxf import dynblkhelper
from ezdxf.math import Vec3

from . import labels

ENGINE = 'cad-block-v1'
FORMAT = 2                     # Muda quando a leitura guardada muda de conteúdo.
RENAMED = .93                  # Bloco com outro nome e o mesmo desenho.
DIFFERENT = .12                # Desconto quando nenhum atributo coincide.
KEEP = 60
# Propriedades de exibição: não dizem nada sobre a forma do símbolo.
LOOK = {'handle', 'owner', 'layer', 'color', 'true_color', 'color_name', 'linetype', 'lineweight', 'ltscale', 'invisible',
        'paperspace', 'transparency', 'extrusion', 'material_handle', 'visualstyle_handle', 'plotstyle_handle', 'plotstyle_enum',
        'shadow_mode'}
# Campos que o aplicativo grava junto dos atributos do bloco.
OWN = {'score', 'symbol_score', 'engine', 'method', 'min_score', 'sample_block', 'nomenclature_validation',
       'cad_review_reason', 'exclusion_zone_id', 'survey'}


def true_name(doc, name):
    """Nome do bloco original: cópias de bloco dinâmico são *U12 e as de referência ligada, XREF$0$NOME."""
    block = doc.blocks.get(name)
    if block is not None:
        origin = doc.entitydb.get(dynblkhelper.get_dynamic_block_record_handle(block.block_record) or '0')
        if origin is not None and origin.dxf.hasattr('name'):
            name = origin.dxf.name
    return re.sub(r'^.*\$\d+\$', '', name)


def _outline(entity):
    """Pontos e medidas que identificam uma entidade do bloco; None quando não é desenho."""
    kind, dxf = entity.dxftype(), entity.dxf
    if kind == 'ATTDEF':
        return None
    if kind == 'LINE':
        points, extra = sorted([tuple(dxf.start), tuple(dxf.end)]), ()
    elif kind in ('CIRCLE', 'ARC'):
        points, extra = [tuple(dxf.center)], (dxf.radius, *((dxf.start_angle, dxf.end_angle) if kind == 'ARC' else ()))
    elif kind == 'LWPOLYLINE':
        points, extra = [(p[0], p[1], 0) for p in entity.get_points('xy')], (int(entity.closed),)
    elif kind == 'POLYLINE':
        points, extra = [tuple(v.dxf.location) for v in entity.vertices], (int(entity.is_closed),)
    elif kind == 'INSERT':
        points, extra = [tuple(dxf.insert)], (dxf.name, dxf.get('rotation', 0))
    elif kind in ('TEXT', 'MTEXT'):
        points, extra = [tuple(dxf.insert)], (entity.plain_text() if kind == 'MTEXT' else dxf.text,)
    else:
        known = sorted((k, v) for k, v in entity.dxfattribs().items() if k not in LOOK)
        points = [tuple(v) for v in getattr(entity, 'control_points', ())] + [tuple(v) for _, v in known if isinstance(v, Vec3)]
        extra = [v for _, v in known if isinstance(v, (int, float, str))]
    return points, [kind, [[round(v, 3)+0. for v in p] for p in points], [round(v, 3) if isinstance(v, float) else v for v in extra]]


def _block(doc, block):
    """Nome verdadeiro, resumo do desenho e tamanho do bloco."""
    parts, low, high = [], [math.inf, math.inf], [-math.inf, -math.inf]
    for entity in block:
        seen = _outline(entity)
        if seen is None:
            continue
        points, part = seen
        parts.append(json.dumps(part, ensure_ascii=False))
        radius = entity.dxf.get('radius', 0) if entity.dxftype() in ('CIRCLE', 'ARC') else 0
        for x, y, *_ in points:
            low, high = [min(low[0], x-radius), min(low[1], y-radius)], [max(high[0], x+radius), max(high[1], y+radius)]
    size = max(high[0]-low[0], high[1]-low[1]) if parts and high[0] >= low[0] else 0.
    return {'name': true_name(doc, block.name), 'size': round(float(size), 4),
            'shape': hashlib.sha1('|'.join(sorted(parts)).encode()).hexdigest()[:16] if len(parts) > 1 else None}


def _lines(item):
    """Linhas de um texto do CAD: [texto, esquerda, base, largura, altura], medidas aproximadas."""
    if item.dxftype() == 'MTEXT':
        height, content = float(item.dxf.get('char_height', 1) or 1), [t.strip() for t in item.plain_text(split=True)]
        place, anchor = item.dxf.insert, int(item.dxf.get('attachment_point', 1) or 1)
        across, down = (anchor-1) % 3/2, (anchor-1)//3/2
        step = 1.667*height*float(item.dxf.get('line_spacing_factor', 1) or 1)
        top = place[1]+down*(height+step*(len(content)-1))
        return [[t, round(place[0]-across*.7*height*len(t), 4), round(top-height-k*step, 4), round(.7*height*len(t), 4), round(height, 4)]
                for k, t in enumerate(content) if t]
    content, height = (item.dxf.text or '').strip(), float(item.dxf.get('height', 1) or 1)
    if not content:
        return []
    align, place, _ = item.get_placement()
    width = .7*height*len(content)
    left = place[0]-width*(.5 if 'CENTER' in align.name or align.name == 'MIDDLE' else 1 if 'RIGHT' in align.name else 0)
    base = place[1]-height*(1 if align.name.startswith('TOP') else .5 if align.name.startswith('MIDDLE') else 0)
    return [[content, round(left, 4), round(base, 4), round(width, 4), round(height, 4)]]


def index(doc):
    """Resumo do desenho aberto: blocos, inserções, textos que servem de etiqueta e linhas de texto."""
    blocks, inserts, texts, lines = {}, {}, [], []

    def walk(insert, chain, inherited, seen, parent_visible=True, scale=1.):
        name = insert.dxf.name
        if len(chain) > 24 or name in seen:
            return
        block = doc.blocks.get(name)
        if block is None or block.block.dxf.get('flags', 0) & (4 | 8):
            return
        if name not in blocks:
            blocks[name] = _block(doc, block)
        children = list(block.query('INSERT'))
        for k, unit in enumerate(list(insert.multi_insert()) if insert.mcount > 1 else [insert]):
            key = chain+[f'{insert.dxf.handle or name}:{k}']
            layer = unit.dxf.layer if unit.dxf.layer != '0' else inherited
            record = doc.layers.get(layer) if layer in doc.layers else None
            # Uma inserção só aparece quando ela, o layer e todos os conjuntos acima dela estão visíveis.
            # Layer usado e ausente da tabela vale como ligado: é assim que o CAD abre o arquivo.
            visible = bool(parent_visible and not unit.dxf.get('invisible', 0) and
                           (record is None or not record.is_off() and not record.is_frozen()))
            size = scale*max(abs(unit.dxf.get('xscale', 1)), abs(unit.dxf.get('yscale', 1)))
            if children:
                for child in children:
                    walk(child, key, layer, seen | {name}, visible, size)
            else:
                inserts['cad:'+'/'.join(key)] = [int(visible), round(size*blocks[name]['size'], 4)]

    space = doc.modelspace()
    for item in space.query('INSERT'):
        walk(item, [], item.dxf.layer, set())
    for item in space.query('TEXT MTEXT'):
        content = item.plain_text() if item.dxftype() == 'MTEXT' else item.dxf.text
        height = float(item.dxf.get('char_height' if item.dxftype() == 'MTEXT' else 'height', 1) or 1)
        for word in content.split()[:40]:
            if labels.pattern(word):
                width = .7*height*len(word)
                x, y, *_ = item.dxf.insert
                texts.append([word, round(x+width/2, 4), round(y+height/2, 4), round(width, 4), round(height, 4)])
        lines += _lines(item)
    return {'format': FORMAT, 'blocks': blocks, 'inserts': inserts, 'texts': texts, 'lines': lines}


def read(path):
    return index(ezdxf.readfile(path))


_memory, _lock = OrderedDict(), threading.Lock()


def _remember(sha, found):
    with _lock:
        _memory[sha] = found
        while len(_memory) > 3:
            _memory.popitem(last=False)
    return found


def _store(sha, found, cache):
    saved = Path(cache)/f'{sha}.json'
    part = saved.with_suffix(f'.{os.getpid()}.tmp')
    try:
        saved.parent.mkdir(parents=True, exist_ok=True)
        part.write_text(json.dumps(found, ensure_ascii=False), 'utf8')
        os.replace(part, saved)
        for old in sorted(saved.parent.glob('*.json'), key=lambda f: f.stat().st_mtime, reverse=True)[KEEP:]:
            old.unlink(missing_ok=True)
    except OSError:                            # Sem cache a busca continua valendo.
        part.unlink(missing_ok=True)


def keep(doc, sha, cache):
    """Guarda a leitura já na importação, com o arquivo aberto: a primeira busca sai na hora."""
    try:
        found = index(doc)
    except Exception:                          # A busca relê o arquivo e explica o problema.
        return
    _store(sha, found, cache)
    _remember(sha, found)


def load(path, sha, cache=None):
    """Leitura do DXF: da memória, do cache em disco ou do próprio arquivo."""
    with _lock:
        if sha in _memory:
            _memory.move_to_end(sha)
            return _memory[sha]
    if cache:
        try:
            found = json.loads((Path(cache)/f'{sha}.json').read_text('utf8'))
            if found.get('format') == FORMAT:
                return _remember(sha, found)
        except (OSError, ValueError, AttributeError):
            pass
    found = read(path)
    if cache:
        _store(sha, found, cache)
    return _remember(sha, found)


def tags(attrs):
    """Atributos do bloco com os números trocados por #: D-01 e D-02 são o mesmo tipo."""
    return {k: re.sub(r'\d+', '#', str(v).strip().upper()) for k, v in attrs.items() if k not in OWN and not k.startswith('_')}


def likeness(one, two, blocks):
    """Semelhança de 0 a 1 entre duas inserções (bloco, atributos)."""
    a, b = blocks.get(one[0], {}), blocks.get(two[0], {})
    if one[0] == two[0] or a and a.get('name') == b.get('name'):
        score = 1.
    elif a.get('shape') and a.get('shape') == b.get('shape'):
        score = RENAMED
    else:
        return 0.
    names = set(one[1]) | set(two[1])
    if names:
        score -= DIFFERENT*(1-sum(one[1].get(n) == two[1].get(n) for n in names)/len(names))
    return round(score, 4)


def _place(row, index, unit):
    """Posição e meio lado da inserção, em altura de texto de 8 pontos."""
    return row['attrs']['_cad_x']*unit, row['attrs']['_cad_y']*unit, index['inserts'].get(row['source_key'], [1, 0])[1]/2*unit


def _label(row, index, words, unit):
    """Etiqueta de uma inserção: atributo numerado do próprio bloco ou texto ao lado dela."""
    for tag, value in sorted(row['attrs'].items()):
        if tag not in OWN and not tag.startswith('_') and '#' in labels.pattern(value):
            return {'text': str(value), 'tag': tag}
    return labels.beside(words, *_place(row, index, unit))


def compare(index, rows, sample=None, min_score=.86, with_text=False, rules=(), category=None):
    """Pontua as inserções escolhidas. Devolve {id da marcação: campos a gravar} e um aviso, quando houver.

    A referência é o bloco da amostra. Sem amostra, ou quando o usuário incluiu um bloco
    diferente dela, vale o próprio bloco, com os atributos mais comuns entre as cópias.
    """
    blocks, out = index['blocks'], {}
    common = {}
    for name in {r['block'] for r in rows}:
        kinds = Counter(json.dumps(tags(r['attrs']), sort_keys=True) for r in rows if r['block'] == name)
        common[name] = json.loads(max(sorted(kinds), key=kinds.get))
    reference = (sample['block'], tags(sample['attrs'])) if sample else None
    for row in rows:
        own = (row['block'], tags(row['attrs']))
        score = likeness(reference, own, blocks) if reference else 0.
        against = reference
        if score < .65:
            against = (row['block'], common[row['block']])
            score = likeness(against, own, blocks)
        out[row['id']] = {'score': score, 'method': 'cad-block', 'engine': ENGINE, 'min_score': min_score,
                          'sample_block': blocks.get(against[0], {}).get('name', against[0])}
    if not with_text:
        return {key: value for key, value in out.items() if value['score'] >= min_score}, None
    # O desenho pode estar em metro ou milímetro: as distâncias valem pela altura dos textos.
    heights = sorted(h for *_, h in index['texts'] if h > 0)
    unit = 8/heights[len(heights)//2] if heights else 1.
    words = [dict(text=t, x=x*unit, y=y*unit, w=w*unit, h=h*unit) for t, x, y, w, h in index['texts']]
    # Sem amostra, vale a etiqueta mais comum entre os blocos escolhidos.
    found = [w for w in (_label(r, index, words, unit) for r in ([sample] if sample else sorted(rows, key=lambda r: r['source_key'])[:100])) if w]
    if not found:
        return ({key: value for key, value in out.items() if value['score'] >= min_score},
                'Não há etiqueta de texto no bloco da amostra nem ao lado dele: a busca considerou só o bloco.')
    often = Counter(labels.pattern(w['text']) for w in found)
    wanted = max(found, key=lambda w: often[labels.pattern(w['text'])])
    if wanted.get('tag'):                      # Etiqueta no atributo: cada inserção traz a própria.
        places, words = [], []
        for k, row in enumerate(rows):         # Lugares afastados: nenhuma etiqueta passa para o vizinho.
            places.append((k*1000., 0., 0.))
            value = str(row['attrs'].get(wanted['tag'], ''))
            if '#' in labels.pattern(value):
                words.append(dict(text=value, x=k*1000., y=0., w=0, h=0))
    else:
        places = [_place(row, index, unit) for row in rows]
    judged = labels.judge([dict(out[r['id']], id=r['id']) for r in rows], places, words, wanted, rules, category, min_score,
                          source='cad-attribute' if wanted.get('tag') else 'cad-text')
    result = {}
    for match in judged:
        label = match.pop('label', None)
        result[match.pop('id')] = dict(match, **({'nomenclature_validation': label} if label else {}))
    return result, None
