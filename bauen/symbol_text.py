"""Preview/apply an entire nomenclature family with independent symbol evidence."""
from collections import Counter,defaultdict
import hashlib
import json
import math
import secrets
import time

from flask import jsonify
from . import zones
from .db import connect,now,audit,uid
from .storage import digest
from .text_validation import valid_region
from .code_ocr import read_codes
from .labels import reading_score


def associate(labels,symbols,W,H):
    # First reserve mutually unambiguous matches. Only then consider alternatives
    # for crowded groups; an equally plausible competing label remains pending.
    results=[]; choices=[]
    for label in labels:
        possible=sorted((math.hypot((s['x']-label['x'])*W,(s['y']-label['y'])*H),i)
                        for i,s in enumerate(symbols))
        possible=[v for v in possible if v[0]<=max(14,min(24,label['height_pt']*2.5))]
        choices.append(possible)
        results.append(dict(label,label_x=label['x'],label_y=label['y'],outcome='ambiguous' if label.get('ambiguous_ocr') else 'text_only'))
    remaining={i for i,r in enumerate(results) if r['outcome']!='ambiguous' and choices[i]}
    used=set()
    while remaining:
        proposals=defaultdict(list)
        for i in sorted(remaining):
            available=[v for v in choices[i] if v[1] not in used]
            if available and (len(available)==1 or available[1][0]-available[0][0]>=2):
                distance,index=available[0];proposals[index].append((distance,i))
        accepted=[]
        for index,group in sorted(proposals.items()):
            group.sort();distance,i=group[0]
            # Check all other unresolved labels, including those with ambiguous
            # alternatives, before reserving a shared symbol.
            rivals=[d for j in range(len(results)) if j!=i and (j in remaining or results[j]['outcome']=='ambiguous') for d,k in choices[j] if k==index]
            if rivals and min(rivals)-distance<2:continue
            symbol=symbols[index]
            results[i].update(x=symbol['x'],y=symbol['y'],outcome='matched',symbol_index=index,
                              symbol_evidence=symbol,distance_pt=round(distance,2))
            accepted.append(i);used.add(index)
        if not accepted:break
        remaining.difference_update(accepted)
    for i in remaining:results[i]['outcome']='ambiguous'
    return results


def register(app,root,Problem,data,file_row,rules_for):
    dbpath=app.config['DB_PATH'];scope=app.config['SCOPE'];cache={}
    def context(db,id,page,pattern=None):
        file=file_row(db,id);meta=json.loads(file['metadata'])
        if file['kind']!='pdf' or file['status']!='ready' or type(page)!=int or not 0<=page<len(meta['pages']):raise Problem('Abra uma página PDF pronta.')
        rules=[r for r in rules_for(db,file['project_id']) if r.get('active',True)]
        # Uma etiqueta por leitura: a pedida, ou a família RJ45 quando nada é informado.
        rules=[r for r in rules if (r['pattern']==pattern if pattern else r['family']=='RJ45')]
        if not rules:raise Problem('Associe a etiqueta, como TM#, a um equipamento antes de analisar.')
        marks=[dict(r) for r in db.execute(f'SELECT * FROM marks WHERE file_id=? AND page=? AND {scope.marks()} ORDER BY id',(id,page))]
        masks=zones.load(db,id,page)
        signature=dict(file=dict(file),rules=rules,zones=masks,marks=[(r['id'],r['version']) for r in marks])
        fingerprint=hashlib.sha256(json.dumps(signature,sort_keys=True).encode()).hexdigest()
        return file,rules,marks,masks,fingerprint

    @app.post('/api/v1/files/<id>/symbol-text/preview')
    def preview(id):
        body=data();page=body.get('page');color=body.get('color','magenta');pattern=body.get('pattern')
        if pattern is not None and not isinstance(pattern,str):raise Problem('Etiqueta inválida.')
        if color not in ('magenta','gray'):raise Problem('Escolha leitura magenta ou preto/cinza.')
        try:region=valid_region(body.get('region') or dict(x=0,y=0,width=1,height=1))
        except ValueError as e:raise Problem(str(e)) from e
        with connect(dbpath) as db:file,rules,current,masks,fingerprint=context(db,id,page,pattern)
        source=file['path']
        if digest(source)!=file['sha256']:raise Problem('O PDF original foi alterado. Reimporte antes de analisar.')
        try:
            with app.extensions['analysis_compute'](5,'Lendo códigos e contornos…',sources=[(source,file['sha256'])]):
                labels,symbols,warnings,report,(W,H)=read_codes(source,page,rules,region,color)
        except ValueError as e:raise Problem(str(e)) from e
        excluded=len(labels)-len(zones.outside(masks,labels,page))
        labels=zones.outside(masks,labels,page);symbols=zones.outside(masks,symbols,page)
        results=associate(labels,symbols,W,H)
        # Every proposed position is independently checked against exclusions.
        results=zones.outside(masks,results,page)
        for r in results:
            near=sorted(((math.hypot((r['x']-m['x'])*W,(r['y']-m['y'])*H),m) for m in current),key=lambda v:v[0])
            near=[v for v in near if v[0]<max(4,min(7,r['height_pt']*.9))]
            # Text-only marks lie at the label rather than the symbol center.
            for m in current:
                if m['source']=='pdf-text' and math.hypot((r['label_x']-m['x'])*W,(r['label_y']-m['y'])*H)<5 and all(m['id']!=v[1]['id'] for v in near):near.append((0,m))
            if near:
                r['existing_id']=near[0][1]['id'];r['existing_status']=near[0][1]['status']
                r['existing_category']=near[0][1]['category_id']
        shared_existing=defaultdict(list)
        for r in results:
            if r.get('existing_id'):shared_existing[r['existing_id']].append(r)
        for group in shared_existing.values():
            if len(group)>1:
                for r in group:r['outcome']='ambiguous'
        by_code=[]
        for code in sorted({v['code'] for v in results}):
            rows=[v for v in results if v['code']==code]
            by_code.append(dict(code=code,positions=len(rows),points_rj45=sum(r['points_rj45'] for r in rows),
                matched=sum(r['outcome']=='matched' for r in rows),text_only=sum(r['outcome']=='text_only' for r in rows),
                ambiguous=sum(r['outcome']=='ambiguous' for r in rows),existing=sum('existing_id' in r for r in rows)))
        paired={r['symbol_index'] for r in results if r.get('symbol_index') is not None}
        unlabeled=[s for i,s in enumerate(symbols) if i not in paired]
        counts=dict(Counter(r['outcome'] for r in results))
        counts['outlines_without_code']=len(unlabeled)
        for key in ('matched','text_only','ambiguous'):counts.setdefault(key,0)
        with connect(dbpath) as db:
            if context(db,id,page,pattern)[-1]!=fingerprint or digest(source)!=file['sha256']:raise Problem('Dados mudaram durante a análise. Gere outra prévia.',409)
        token=secrets.token_urlsafe(32)
        for key in list(cache):
            if time.monotonic()-cache[key]['created']>900:cache.pop(key)
        while len(cache)>=4:cache.pop(next(iter(cache)))
        cache[token]=dict(created=time.monotonic(),file_id=id,page=page,pattern=pattern,rows=results,fingerprint=fingerprint,
                          report=report,by_code=by_code,counts=counts)
        return jsonify(preview_token=token,counts=counts,by_code=by_code,labels=results,unlabeled_symbols=unlabeled,
            warnings=warnings,diagnostics=report,excluded_zones=excluded,dry_run=True,
            note='As posições são candidatas e entram pendentes.'+
                 (' TM2 representa uma posição com dois RJ45.' if any(r['family']=='RJ45' for r in rules) else ''))

    @app.post('/api/v1/files/<id>/symbol-text/apply')
    def apply(id):
        body=data();token=body.get('preview_token')
        if not isinstance(token,str):raise Problem('Prévia inválida.',400)
        saved=cache.get(token)
        if not saved or saved['file_id']!=id or time.monotonic()-saved['created']>900:raise Problem('Prévia expirada ou inválida. Analise novamente.',409)
        include_text=body.get('include_text_only',True)
        if type(include_text)!=bool:raise Problem('Opção de pendências inválida.')
        added=annotated=preserved=0
        with connect(dbpath) as db:
            db.execute('BEGIN IMMEDIATE')
            file,rules,current,masks,fingerprint=context(db,id,saved['page'],saved['pattern'])
            if fingerprint!=saved['fingerprint'] or digest(file['path'])!=file['sha256']:raise Problem('Prévia desatualizada. Analise novamente.',409)
            for r in saved['rows']:
                if r['outcome']=='ambiguous' or (r['outcome']=='text_only' and not include_text):continue
                evidence=dict(code=r['code'],source=r['origin'],confidence=r['confidence'],
                    points_rj45=r['points_rj45'],family=r['family'],category_from_text=r['category_id'],
                    compatible_categories=r['compatible_categories'],outcome=r['outcome'],review_required=True,
                    label_x=r['label_x'],label_y=r['label_y'])
                if r.get('existing_id'):
                    row=next(m for m in current if m['id']==r['existing_id']);attrs=json.loads(row['attrs'])
                    if row['status']=='rejected':preserved+=1;continue
                    # Never relabel a reviewed incompatible device implicitly.
                    if row['category_id'] not in [r['category_id'],*r['compatible_categories']]:preserved+=1;continue
                    old=attrs.get('nomenclature_validation',{})
                    if old.get('code') and old['code']!=r['code']:preserved+=1;continue
                    attrs['nomenclature_validation']=evidence
                    if r.get('symbol_evidence'):attrs['symbol_text_outline']=r['symbol_evidence']
                    after=dict(row,attrs=json.dumps(attrs,ensure_ascii=False))
                    if after['attrs']==row['attrs']:preserved+=1;continue
                    db.execute('UPDATE marks SET attrs=?,version=version+1,updated=? WHERE id=?',(after['attrs'],now(),row['id']))
                    audit(db,file['project_id'],'symbol-text.annotate',row['id'],before=row,after=after);annotated+=1
                else:
                    attrs=dict(nomenclature_validation=evidence,points_rj45=r['points_rj45'],positions=1,
                               symbol_text_outline=r.get('symbol_evidence'),engine='symbol-text-v1',method='symbol-text',
                               score=reading_score(r['confidence'],r['outcome']=='matched'))
                    mark_id=uid();stamp=now()
                    db.execute('''INSERT INTO marks(id,file_id,page,x,y,category_id,source,source_key,attrs,status,note,created,updated)
                                  VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                        (mark_id,id,saved['page'],r['x'],r['y'],r['category_id'],'pdf-text',
                         'symbol-text:'+mark_id,json.dumps(attrs,ensure_ascii=False),'pending',
                         r['code']+' · '+('Símbolo + texto' if r['outcome']=='matched' else 'Somente texto')+'; conferir na planta.',stamp,stamp))
                    audit(db,file['project_id'],'symbol-text.create',mark_id,after=attrs);added+=1
            audit(db,file['project_id'],'symbol-text.apply',id,after=dict(added=added,annotated=annotated,preserved=preserved,by_code=saved['by_code']))
        cache.pop(body['preview_token'],None)
        return jsonify(found=added,pending=added,annotated=annotated,preserved=preserved,by_code=saved['by_code'])
