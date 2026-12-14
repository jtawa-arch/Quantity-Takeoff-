"""Busca de blocos iguais no DXF em duas etapas: prévia e aplicação.

A prévia fica presa às versões exatas das marcações e das áreas excluídas. Os
achados entram como Pendentes, com a pontuação; a confirmação é sempre outra ação.
"""
import hashlib
import hmac
import json
import math
import secrets

from flask import jsonify, request
from .db import connect, audit, now
from . import cad_search, settings, zones
from .storage import digest


def register(app,root,Problem,data,file_row,project_row,nomenclature_rules):
    dbpath=app.config['DB_PATH'];scope=app.config['SCOPE'];secret=secrets.token_bytes(32)

    def drawing(file):
        """Leitura do DXF original, conferido com o arquivo importado."""
        if file['kind'] not in ('dxf','dwg') or file['status']!='ready':raise Problem('Abra um DXF pronto para revisar blocos.')
        source=file['converted_path'] or file['path'];metadata=json.loads(file['metadata'])
        expected=metadata.get('conversion',{}).get('sha256') if file['converted_path'] else file['sha256']
        try:source_sha=digest(source)
        except OSError as exc:raise Problem('CAD original indisponível. Confira a pasta de dados.') from exc
        if source_sha!=expected:raise Problem('O CAD original foi alterado. Reimporte ou vincule novamente o DXF antes de buscar.')
        try:return cad_search.load(source,source_sha,root/'cache'/'cad'),source_sha
        except Exception as exc:raise Problem('Não foi possível ler os blocos do CAD original. Confira o arquivo.') from exc

    def cad_marks(db,id):
        return [dict(r,attrs=json.loads(r['attrs'])) for r in
                db.execute(f"SELECT * FROM marks WHERE file_id=? AND source='cad' AND {scope.marks()} ORDER BY id",(id,))]

    def sample_of(rows,id):
        if id is None:return None
        found=next((r for r in rows if r['id']==id),None)
        if not found:raise Problem('O bloco de amostra não está nesta planta. Selecione outro.')
        return found

    def sensitivity(db,file,value):
        if value is None:return settings.load(project_row(db,file['project_id']))['sensitivity']
        try:return settings.CHECKS['sensitivity'](value)
        except ValueError as exc:raise Problem(str(exc)) from exc

    @app.get('/api/v1/files/<id>/auto-sources')
    def auto_sources(id):
        """Blocos e layers da planta. Com ``like``, traz a semelhança com o bloco dessa marcação."""
        with connect(dbpath) as db:
            file=file_row(db,id);rows=cad_marks(db,id);sample=sample_of(rows,request.args.get('like') or None)
        groups={};out=[]
        for row in rows:groups.setdefault((row['block'],row['layer']),[]).append(row)
        if not rows:return jsonify([])
        index,_=drawing(file)
        for (block,layer),group in groups.items():
            item={'block':block,'layer':layer,'name':index['blocks'].get(block,{}).get('name',block),'candidates':len(group),
                  'confirmed':sum(r['status']=='confirmed' for r in group),'rejected':sum(r['status']=='rejected' for r in group)}
            if sample:
                wanted=(sample['block'],cad_search.tags(sample['attrs']))
                item['score']=max(cad_search.likeness(wanted,(block,cad_search.tags(r['attrs'])),index['blocks']) for r in group)
            out.append(item)
        return jsonify(sorted(out,key=lambda i:(-i.get('score',0),-i['candidates'],i['block'],i['layer'])))

    def build(db,id,body):
        file=file_row(db,id);category=body.get('category_id');sources=body.get('sources');with_text=body.get('with_text',False)
        if not isinstance(sources,list) or not 0<len(sources)<=500:raise Problem('Selecione os blocos/layers.')
        if not scope.category(db,category):raise Problem('Selecione um equipamento válido.')
        if type(with_text)!=bool:raise Problem('Opção Símbolo + texto inválida.')
        selected=set()
        for source in sources:
            if not isinstance(source,dict) or not all(isinstance(source.get(k),str) for k in ('block','layer')):
                raise Problem('Bloco/layer inválido.')
            selected.add((source['block'],source['layer']))
        min_score=sensitivity(db,file,body.get('min_score'));index,source_sha=drawing(file)
        every=cad_marks(db,id);sample=sample_of(every,body.get('sample'))
        rows=[r for r in every if (r['block'],r['layer']) in selected]
        if not rows:raise Problem('Nenhum bloco corresponde à seleção.')
        masks=zones.load(db,id);open_rows=[];reopen=[];eligible=[];scores={}
        counts=dict(selected=len(rows),hidden=0,outside_page=0,excluded_zones=0,rejected=0,below=0,
                    already_confirmed=0,already_pending=0,reclassified=0,will_update=0,will_reopen=0)
        for row in rows:
            if row['status']=='rejected':counts['rejected']+=1;continue
            reason=None
            if not index['inserts'].get(row['source_key'],[0])[0]:reason='hidden'
            elif not all(math.isfinite(row[k]) and 0<=row[k]<=1 for k in ('x','y')):reason='outside_page'
            elif zones.inside(masks,row['x'],row['y'],row['page']):reason='excluded_zones'
            if reason is None:open_rows.append(row);continue
            counts[reason]+=1
            if row['status']=='confirmed':reopen.append((row,reason));counts['will_reopen']+=1
        rules=nomenclature_rules(db,file['project_id']) if with_text else []
        warning=None
        if open_rows:scores,warning=cad_search.compare(index,open_rows,sample,min_score,with_text,rules,category)
        for row in open_rows:
            found=scores.get(row['id'])
            if found is None:counts['below']+=1;continue
            eligible.append(row)
            if row['category_id']==category and row['status']=='confirmed':counts['already_confirmed']+=1
            elif row['category_id']==category and all(row['attrs'].get(k)==v for k,v in found.items()):counts['already_pending']+=1
            else:
                counts['will_update']+=1
                if row['category_id'] and row['category_id']!=category:counts['reclassified']+=1
        frozen={'file':id,'version':file['version'],'category':category,'sources':sorted(selected),
                'sample':body.get('sample'),'with_text':with_text,'min_score':min_score,
                'marks':[(r['id'],r['version'],r['status'],r['category_id'],r['x'],r['y'],index['inserts'].get(r['source_key'])) for r in rows],
                'scores':scores,'zones':masks,'sha256':file['sha256'],'source_sha256':source_sha}
        token=hmac.new(secret,json.dumps(frozen,sort_keys=True).encode(),hashlib.sha256).hexdigest()
        return file,category,eligible,scores,reopen,counts,warning,token

    @app.post('/api/v1/files/<id>/auto-count-cad/preview')
    def cad_preview(id):
        with connect(dbpath) as db:
            file,category,rows,scores,reopen,counts,warning,token=build(db,id,data())
        return jsonify(counts=counts,preview_token=token,eligible_ids=[r['id'] for r in rows],
                       scores={r['id']:scores[r['id']]['score'] for r in rows},warning=warning,category_id=category,file_id=id)

    def rewrite(db,file,row,**values):
        """Grava a marcação e registra o antes e o depois no Histórico."""
        stored=dict(row,attrs=json.dumps(row['attrs'],ensure_ascii=False))
        db.execute('UPDATE marks SET '+','.join(f'{k}=?' for k in values)+',version=version+1,updated=? WHERE id=?',
                   (*values.values(),now(),row['id']))
        # Assinado pela busca: o ponto só passa a ser decisão do usuário quando ele confirma, exclui ou altera.
        audit(db,file['project_id'],'mark.update',row['id'],stored,dict(db.execute('SELECT * FROM marks WHERE id=?',(row['id'],)).fetchone()),author='Buscar iguais')

    @app.post('/api/v1/files/<id>/auto-count-cad')
    def cad_apply(id):
        body=data();updated=0
        with connect(dbpath) as db:
            db.execute('BEGIN IMMEDIATE')
            file,category,rows,scores,reopen,counts,warning,token=build(db,id,body)
            if not isinstance(body.get('preview_token'),str) or not hmac.compare_digest(body['preview_token'],token):
                raise Problem('A prévia está ausente ou mudou. Gere outra prévia antes de aplicar.',409)
            for row in rows:
                found=scores[row['id']]
                if row['category_id']==category and (row['status']=='confirmed' or all(row['attrs'].get(k)==v for k,v in found.items())):continue
                attrs={k:v for k,v in row['attrs'].items() if k not in cad_search.OWN}|found
                rewrite(db,file,row,category_id=category,status='pending',attrs=json.dumps(attrs,ensure_ascii=False));updated+=1
            for row,reason in reopen:
                rewrite(db,file,row,status='pending',attrs=json.dumps(row['attrs']|{'cad_review_reason':reason},ensure_ascii=False))
            audit(db,file['project_id'],'auto.cad',id,after=dict(counts,category_id=category,with_text=bool(body.get('with_text'))))
        return jsonify(found=updated,pending=updated,reopened=counts['will_reopen'],excluded_preserved=counts['rejected'],counts=counts,warning=warning)
