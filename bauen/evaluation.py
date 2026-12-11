"""Offline, one-to-one detection evaluation against explicitly reviewed PDF scopes.

No database writes, threshold tuning or automatic gold-label generation occur here.
Only fully annotated (file SHA-256, zero-based page, category) scopes are scored.
"""
from collections import defaultdict, deque
import math
import re

from . import __version__


def _number(value, minimum=0, maximum=float('inf')):
    if isinstance(value, bool) or not isinstance(value, (float, int)):
        raise ValueError('Coordenada ou dimensão inválida.')
    if not math.isfinite(value) or not minimum <= value <= maximum:
        raise ValueError('Coordenada ou dimensão fora dos limites.')
    return float(value)


def _point(record):
    return {'id':str(record['id']), 'x':_number(record['x'],0,1),
            'y':_number(record['y'],0,1)}


def _file_map(export):
    if export.get('schema_version') != '1.0':
        raise ValueError('Use uma exportação JSON BAUEN com schema_version 1.0.')
    result={}
    for file in export['files']:
        if file['id'] in result:
            raise ValueError('ID de arquivo repetido na exportação.')
        if not re.fullmatch(r'[0-9a-fA-F]{64}',file['sha256']):
            raise ValueError('SHA-256 inválido.')
        result[file['id']]=file
    return result


def make_ground_truth(export, scopes, reviewer, *, complete=False, allow_reviewed_auto=False):
    """Freeze an independently checked manual export, never a detector's own output.

    scopes: iterable of (file_id, zero-based page, category_id). The caller must
    explicitly attest completeness; pending marks in a selected scope block it.
    """
    if not complete or not isinstance(reviewer,str) or not reviewer.strip():
        raise ValueError('Informe o revisor e confirme a anotação completa de cada escopo.')
    files=_file_map(export);out=[];seen=set()
    for file_id,page,category in scopes:
        file=files[file_id]
        if file['kind']!='pdf' or file['status']!='ready':
            raise ValueError('A bancada inicial aceita somente PDF pronto.')
        pages=file['metadata']['pages']
        if type(page)!=int or not 0<=page<len(pages) or not isinstance(category,str) or not category:
            raise ValueError('Página ou equipamento inválido.')
        key=(file['sha256'].lower(),page,category)
        if key in seen:raise ValueError('Escopo duplicado.')
        seen.add(key)
        rows=[m for m in export['occurrences'] if
              (m['file_id'],m['page'],m['category_id'])==(file_id,page,category)]
        if any(m['status']=='pending' for m in rows):
            raise ValueError('Há pendências no escopo. Termine a conferência antes de criar o gabarito.')
        confirmed=[m for m in rows if m['status']=='confirmed']
        if not allow_reviewed_auto and any(m['source']!='manual' for m in confirmed):
            raise ValueError('Gabarito contém detecções automáticas. Use levantamento manual independente ou declare a revisão individual.')
        points=[_point(m) for m in confirmed]
        out.append({'file_sha256':key[0],'file_name':file['name'],'page':page,
                    'category_id':category,'width':_number(pages[page]['width'],1e-9),
                    'height':_number(pages[page]['height'],1e-9),'complete':True,'points':points})
    if not out:raise ValueError('Selecione pelo menos um escopo completo.')
    result={'evaluation_schema':'1.0','reviewed_by':reviewer.strip(),
            'reviewed_at':export.get('exported_at'),
            'source_project_id':export.get('project',{}).get('id'),
            'source_application_version':export.get('application_version'),
            'reviewed_automatic_labels':allow_reviewed_auto,'scopes':out}
    return validate_ground_truth(result)


def validate_ground_truth(truth):
    """Validate imported references without manufacturing predictions or labels."""
    if not isinstance(truth,dict) or truth.get('evaluation_schema')!='1.0':
        raise ValueError('Formato de gabarito inválido. Use o JSON da bancada BAUEN.')
    reviewer=truth.get('reviewed_by')
    if not isinstance(reviewer,str) or not reviewer.strip() or len(reviewer)>120:
        raise ValueError('Gabarito precisa identificar o revisor, com até 120 caracteres.')
    if type(truth.get('reviewed_automatic_labels',False))!=bool:
        raise ValueError('Declaração de revisão inválida.')
    scopes=truth.get('scopes')
    if not isinstance(scopes,list) or not 1<=len(scopes)<=200:
        raise ValueError('O gabarito deve conter de 1 a 200 escopos de página/equipamento.')
    seen=set();total=0
    for scope in scopes:
        if not isinstance(scope,dict):raise ValueError('Escopo de gabarito inválido.')
        sha=scope.get('file_sha256');page=scope.get('page');category=scope.get('category_id')
        if not isinstance(sha,str) or not re.fullmatch(r'[0-9a-fA-F]{64}',sha):
            raise ValueError('SHA-256 inválido no gabarito.')
        if type(page)!=int or not 0<=page<100 or not isinstance(category,str) or not 1<=len(category)<=80:
            raise ValueError('Página ou equipamento inválido no gabarito.')
        key=(sha.lower(),page,category)
        if key in seen or scope.get('complete') is not True:
            raise ValueError('O gabarito contém escopo repetido ou incompleto.')
        seen.add(key)
        _number(scope.get('width'),1e-9);_number(scope.get('height'),1e-9)
        points=scope.get('points')
        if not isinstance(points,list):raise ValueError('Lista de posições inválida no gabarito.')
        total+=len(points)
        if total>30000:raise ValueError('Gabarito limitado a 30.000 posições.')
        ids=set()
        for record in points:
            if not isinstance(record,dict) or not isinstance(record.get('id'),str) or not 1<=len(record['id'])<=128:
                raise ValueError('Identificador de posição inválido no gabarito.')
            _point(record)
            if record['id'] in ids:raise ValueError('ID de posição repetido no gabarito.')
            ids.add(record['id'])
    return truth


def match_points(truth, predictions, width, height, tolerance):
    """Maximum cardinality matching within a fixed radius in PDF points.

    A spatial grid bounds neighbor lookup; augmenting paths avoid greedy
    undercounting when two nearby devices share candidate predictions.
    """
    grid=defaultdict(list)
    for j,p in enumerate(truth):
        grid[(math.floor(p['x']*width/tolerance),math.floor(p['y']*height/tolerance))].append(j)
    edges=[]
    for p in predictions:
        px,py=p['x']*width,p['y']*height
        gx,gy=math.floor(px/tolerance),math.floor(py/tolerance);near=[]
        for dx in (-1,0,1):
            for dy in (-1,0,1):
                for j in grid.get((gx+dx,gy+dy),[]):
                    distance=math.hypot(px-truth[j]['x']*width,py-truth[j]['y']*height)
                    if distance<=tolerance:near.append((distance,j))
        edges.append([j for _,j in sorted(near)])
    owners={};paired={}
    for start in range(len(predictions)):
        queue=deque([start]);visited={start};parents={};free=None
        while queue and free is None:
            i=queue.popleft()
            for j in edges[i]:
                if j in parents:continue
                parents[j]=i
                if j not in owners:free=j;break
                previous=owners[j]
                if previous not in visited:visited.add(previous);queue.append(previous)
        while free is not None:
            i=parents[free];old=paired.get(i)
            owners[free]=i;paired[i]=free;free=old
    return sorted((j,i) for i,j in paired.items())


def _metrics(tp,fp,fn):
    return {'tp':tp,'fp':fp,'fn':fn,
            'precision':tp/(tp+fp) if tp+fp else None,
            'recall':tp/(tp+fn) if tp+fn else None,
            'f1':2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else None}


def evaluate(ground_truth, export, tolerance_pt=6, sources=('pdf-auto',)):
    tolerance=_number(tolerance_pt,1e-9)
    validate_ground_truth(ground_truth)
    if ground_truth.get('evaluation_schema')!='1.0' or not ground_truth.get('reviewed_by','').strip():
        raise ValueError('Gabarito sem formato/revisor válido.')
    scopes=ground_truth.get('scopes',[])
    if not scopes:raise ValueError('Gabarito sem escopos.')
    if not sources or set(sources)-{'pdf-auto','pdf-text','manual','cad'}:
        raise ValueError('Origem das previsões inválida.')
    files=_file_map(export);available=defaultdict(list)
    for file in files.values():available[file['sha256'].lower()].append(file)
    indexed=defaultdict(list);prediction_ids=set()
    for m in export['occurrences']:
        if m['source'] not in sources or m['status']=='rejected':continue
        if m['id'] in prediction_ids:raise ValueError('ID de previsão duplicado.')
        prediction_ids.add(m['id'])
        file=files[m['file_id']]
        if m['status'] not in ('pending','confirmed') or type(m['page'])!=int or not 0<=m['page']<len(file['metadata']['pages']):
            raise ValueError('Estado ou página de previsão inválido.')
        indexed[(file['sha256'].lower(),m['page'],m['category_id'])].append(
            dict(_point(m),status=m['status']))
    rows=[];seen=set();scored=0
    for scope in scopes:
        sha=scope['file_sha256'].lower();page=scope['page'];category=scope['category_id']
        key=(sha,page,category)
        if scope.get('complete') is not True or key in seen:
            raise ValueError('Escopo incompleto ou duplicado.')
        if type(page)!=int or page<0 or not category:raise ValueError('Escopo inválido.')
        seen.add(key)
        if len(available[sha])!=1:
            raise ValueError('Arquivo do gabarito ausente ou repetido: SHA-256 '+sha)
        file=available[sha][0]
        if file['kind']!='pdf' or file['status']!='ready':raise ValueError('Previsões exigem PDF pronto.')
        pages=file['metadata']['pages']
        if page>=len(pages):raise ValueError('Página do gabarito ausente.')
        width=_number(scope['width'],1e-9);height=_number(scope['height'],1e-9)
        if not math.isclose(width,pages[page]['width'],abs_tol=.01) or not math.isclose(height,pages[page]['height'],abs_tol=.01):
            raise ValueError('Dimensões do gabarito não correspondem ao PDF.')
        truth=[_point(p) for p in scope['points']]
        if len({p['id'] for p in truth})!=len(truth):raise ValueError('ID do gabarito duplicado.')
        pred=indexed[key];scored+=len(pred)
        pairs=match_points(truth,pred,width,height,tolerance)
        matched_truth={j for j,_ in pairs};matched_pred={i for _,i in pairs}
        confirmed=[p for p in pred if p['status']=='confirmed']
        confirmed_tp=len(match_points(truth,confirmed,width,height,tolerance))
        rows.append({'file_sha256':sha,'page':page,'category_id':category,
                     **_metrics(len(pairs),len(pred)-len(pairs),len(truth)-len(pairs)),
                     'confirmed_only':_metrics(confirmed_tp,len(confirmed)-confirmed_tp,len(truth)-confirmed_tp),
                     'matches':[{'truth_id':truth[j]['id'],'prediction_id':pred[i]['id']} for j,i in pairs],
                     'false_positive_ids':[p['id'] for i,p in enumerate(pred) if i not in matched_pred],
                     'missed_truth_ids':[p['id'] for j,p in enumerate(truth) if j not in matched_truth]})
    def total(key=None):
        records=[r[key] if key else r for r in rows]
        return _metrics(*(sum(r[k] for r in records) for k in ('tp','fp','fn')))
    return {'evaluation_schema':'1.0','evaluator_version':__version__,
            'prediction_application_version':export.get('application_version'),
            'tolerance_pt':tolerance,'sources':list(sources),'reviewed_by':ground_truth['reviewed_by'],
            'candidate_metrics':total(),'confirmed_only_metrics':total('confirmed_only'),
            'ignored_predictions_outside_reviewed_scopes':len(prediction_ids)-scored,'scopes':rows}
