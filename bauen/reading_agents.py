"""Read spatial evidence from a PDF page and propose local, reviewable groups."""
from collections import Counter, defaultdict
from math import hypot
from time import perf_counter
import fitz
from .agent_geometry import SheetSpace, distinct_outlines, vector_outlines
from .nomenclature_codes import code_for
from .stroke_codes import read_strokes


def read_page(path, page_number, masks):
    words = []
    with fitz.open(path) as doc:
        page = doc[page_number]
        space = SheetSpace(page)
        native_words = page.get_text('words')
        for word in native_words:
            point = space.position(word[:4])
            if space.contains(point, masks):
                words.append(dict(point,text=word[4]))
        paths = page.get_cdrawings()
        shapes, ignored = vector_outlines(paths, space, masks)
        stroke_words, stroke_shapes = read_strokes(paths,page)
        words.extend(w for w in stroke_words if space.contains(w, masks))
        shapes.extend(s for s in stroke_shapes if space.contains(s, masks))
        distinct = distinct_outlines(shapes, space.width, space.height)
        images = len(page.get_image_info())
        coverage = dict(coordinates=space.describe(), native_words=len(native_words),
                        cad_words=len(stroke_words), outline_candidates=len(shapes),
                        consolidated_outlines=len(shapes) - len(distinct), ignored=dict(ignored),
                        exclusion_zones=len(masks), raster_images=images, raster_processed=False)
        return dict(width=space.width, height=space.height, words=words, shapes=distinct,
                    paths=len(paths), images=images, coverage=coverage)


def exclusive_pairs(labels):
    """Solve small crowded components only if a complete bijection is unique."""
    owners=defaultdict(set)
    for i,(_,_,choices) in enumerate(labels):
        for k in choices:
            owners[k].add(i)
    unseen={i for i,(_,_,choices) in enumerate(labels) if choices}
    pairs={}
    while unseen:
        stack=[unseen.pop()]
        component=set(stack)
        symbols=set()
        while stack:
            i=stack.pop()
            for k in labels[i][2]:
                if k in symbols:
                    continue
                symbols.add(k)
                for j in owners[k] & unseen:
                    unseen.remove(j)
                    component.add(j)
                    stack.append(j)
        if len(component)!=len(symbols) or len(component)>8:
            continue
        remaining={i:set(labels[i][2]) for i in component}
        resolved={}
        # A unique perfect matching admits successive forced edges. Reject ties.
        while remaining:
            forced=next(((i,next(iter(opts))) for i,opts in remaining.items() if len(opts)==1),None)
            if forced is None:
                break
            i,k=forced
            resolved[i]=k
            del remaining[i]
            for opts in remaining.values():
                opts.discard(k)
        if not remaining:
            pairs.update(resolved)
    return pairs


def identify(page,rules):
    groups = defaultdict(list)
    shapes = page['shapes']
    width,height = page['width'],page['height']
    labels = []
    grid = defaultdict(list)
    for index,s in enumerate(shapes):
        grid[int(s['x']*width//24),int(s['y']*height//24)].append(index)
    for word in page['words']:
        rule = code_for(word['text'],rules)
        if not rule:
            continue
        x,y = word['x']*width,word['y']*height
        i,j = int(x//24),int(y//24)
        primary, recovered = [], []
        for a in range(i-1,i+2):
            for b in range(j-1,j+2):
                for k in grid[a,b]:
                    if hypot(shapes[k]['x']*width-x,shapes[k]['y']*height-y)<=min(24,max(10,word['h']*2)):
                        if shapes[k].get('origin') == 'Rebusca vetorial':
                            recovered.append(k)
                        else:
                            primary.append(k)
        labels.append((word, rule, primary or recovered))
    used = set()
    evidence_by_point = {}
    pairs=exclusive_pairs(labels)
    for i,(word,rule,nearby) in enumerate(labels):
        matched=i in pairs
        point = shapes[pairs[i]] if matched else word
        evidence = 'Código e contorno próximo' if matched else ('Associação ambígua' if nearby else 'Somente código')
        groups[(rule['code'],evidence)].append([point['x'],point['y']])
        if matched:
            used.add(pairs[i])
            distance=hypot((point['x']-word['x'])*width,(point['y']-word['y'])*height)
            evidence_by_point[(point['x'],point['y'])]=dict(
                size_pt=min(point['w'],point['h']), signature=point['signature'], distance=round(distance,2), height=word['h'],
                code=rule['code'], source=word.get('origin','Texto do PDF'),
                label_x=word['x'],label_y=word['y'],
                outline_source=point.get('origin', 'Geometria CAD'),
                bbox=[point['x'] - point['w'] / (2 * width), point['y'] - point['h'] / (2 * height),
                      point['x'] + point['w'] / (2 * width), point['y'] + point['h'] / (2 * height)])

    repeated = Counter(s['signature'] for s in shapes)
    for k,s in enumerate(shapes):
        signature = s['signature']
        if k not in used and s.get('origin') != 'Rebusca vetorial' and repeated[signature]>=2:
            shape,w,h,color = signature
            ink = '/'.join(str(round(v*255)) for v in color)
            groups[(f'{shape} {w}×{h} pt · {ink}','Forma repetida sem código associado')].append([s['x'],s['y']])
    page['associations']=evidence_by_point
    return [dict(name=name,evidence=evidence,points=points) for (name,evidence),points in groups.items()]


def analyze(path, page_number, masks, rules, marks, catalog, diagnostics=False):
    from .agent_validation import validate
    from .marker_alignment import alignment_preview
    from .quantity_audit import audit_page, quantify

    started = perf_counter()
    page = read_page(path, page_number, masks)
    read = perf_counter()
    groups = identify(page, rules)
    identified = perf_counter()
    saved, proposed, alerts = audit_page(page, groups, marks, rules, masks)
    reconciled = perf_counter()
    validated, review = validate(page, proposed)
    alignments = alignment_preview(page, marks, lambda code: code_for(code, rules))
    result = dict(alignments=alignments, validated=validated, review=review,
                  quantities=quantify(saved, proposed, catalog), alerts=alerts,
                  words=len(page['words']), paths=page['paths'], images=page['images'], groups=groups)
    if diagnostics:
        result['diagnostics'] = dict(
            coverage=page['coverage'],
            stage_seconds=dict(reading=read - started, identification=identified - read,
                               reconciliation=reconciled - identified, validation=perf_counter() - reconciled),
            candidates=page['shapes'],
            associations=[dict(evidence, x=x, y=y) for (x, y), evidence in page['associations'].items()])
    return result


def register(app,Problem,data,file_row,rules_for):
    import hashlib
    import json

    from .agent_validation import save_validated
    from .db import connect
    from .marker_alignment import apply_alignment
    from .zones import load

    scope = app.config['SCOPE']

    def snapshot(db, file, page_number):
        file_id = file['id']
        masks = load(db, file_id, page_number)
        rules = rules_for(db, file['project_id'])
        marks = []
        for row in db.execute(f'''SELECT id,version,x,y,category_id,status,source,attrs
                                  FROM marks WHERE file_id=? AND page=? AND {scope.marks()} ORDER BY id''', (file_id, page_number)):
            mark = dict(row)
            attrs = json.loads(mark.pop('attrs'))
            evidence = attrs.get('nomenclature_validation') or {}
            mark['code'] = evidence.get('code')
            anchor = attrs.get('symbol_anchor') or attrs.get('agent_validation') or {}
            if anchor.get('x') == mark['x'] and anchor.get('y') == mark['y']:
                mark['bbox'] = anchor.get('bbox')
            marks.append(mark)
        return masks, rules, marks

    @app.post('/api/v1/files/<id>/reading-agents')
    def reading_agents(id):
        body = data()
        page_number = body.get('page')
        with connect(app.config['DB_PATH']) as db:
            file = file_row(db, id)
            if file['kind']!='pdf' or file['status']!='ready':
                raise Problem('Abra uma planta em PDF pronta.')
            if type(page_number)!=int or not 0<=page_number<len(json.loads(file['metadata'])['pages']):
                raise Problem('Página inválida.')
            masks, rules, marks = snapshot(db, file, page_number)
            catalog = {r['id']:(r['name'],r['discipline']) for r in db.execute('SELECT id,name,discipline FROM catalog')}
        with app.extensions['analysis_compute'](10,'Lendo a planta…',sources=[(file['path'],file['sha256'])]):
            result = analyze(file['path'], page_number, masks, rules, marks, catalog,
                             diagnostics=body.get('diagnostics') is True)
        validated = result['validated']
        alignments = result['alignments']
        key = hashlib.sha256(json.dumps([file['sha256'], file['version'], id, page_number,
                                         rules, masks, marks, validated, alignments],
                                        sort_keys=True).encode()).hexdigest()
        if 'apply_key' in body:
            stale = 'A análise mudou. Abra os agentes novamente antes de incorporar.'
            if body['apply_key'] != key:
                raise Problem(stale, 409)
            with connect(app.config['DB_PATH']) as db:
                db.execute('BEGIN IMMEDIATE')
                current = file_row(db, id)
                if (current['version'] != file['version'] or current['sha256'] != file['sha256']
                        or snapshot(db, current, page_number) != (masks, rules, marks)):
                    raise Problem(stale, 409)
                apply_alignment(db, file['project_id'], alignments)
                save_validated(db, file, page_number, validated)
            return dict(added=len(validated), aligned=len(alignments))
        result['validation_key'] = key
        return result
