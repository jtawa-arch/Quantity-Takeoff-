"""Two-phase CAD confirmation, bound to the exact mark and exclusion versions."""
import hashlib
import hmac
import json
import math
import secrets

import ezdxf
from flask import jsonify
from .db import connect, audit, now
from . import zones
from .storage import digest


def visibility(path):
    """Read entity/layer visibility, including hidden ancestors, for legacy imports."""
    doc=ezdxf.readfile(path);result={}
    def walk(insert,chain,inherited,seen,parent_visible=True):
        name=insert.dxf.name
        if len(chain)>24 or name in seen:return
        block=doc.blocks.get(name)
        if block is None or block.block.dxf.get('flags',0)&(4|8):return
        children=list(block.query('INSERT'))
        for k,unit in enumerate(list(insert.multi_insert()) if insert.mcount>1 else [insert]):
            key=chain+[f'{insert.dxf.handle or name}:{k}']
            layer=unit.dxf.layer if unit.dxf.layer!='0' else inherited
            record=doc.layers.get(layer) if layer in doc.layers else None
            visible=bool(parent_visible and record is not None and not record.is_off() and
                         not record.is_frozen() and not unit.dxf.get('invisible',0))
            if children:
                for child in children:walk(child,key,layer,seen|{name},visible)
            else:result['cad:'+'/'.join(key)]=visible
    for item in doc.modelspace().query('INSERT'):walk(item,[],item.dxf.layer,set())
    return result


def register(app,root,Problem,data,file_row):
    dbpath=app.config['DB_PATH'];secret=secrets.token_bytes(32)
    def build(db,id,body):
        file=file_row(db,id);category=body.get('category_id');sources=body.get('sources')
        if file['kind'] not in ('dxf','dwg') or file['status']!='ready':raise Problem('Abra um DXF pronto para revisar blocos.')
        if not isinstance(sources,list) or not 0<len(sources)<=500:raise Problem('Selecione os blocos/layers.')
        if not isinstance(category,str) or not db.execute('SELECT 1 FROM catalog WHERE id=?',(category,)).fetchone():raise Problem('Selecione um equipamento válido.')
        selected=set()
        for source in sources:
            if not isinstance(source,dict) or not all(isinstance(source.get(k),str) for k in ('block','layer')):
                raise Problem('Bloco/layer inválido.')
            selected.add((source['block'],source['layer']))
        rows=[dict(r) for r in db.execute("SELECT * FROM marks WHERE file_id=? AND source='cad' ORDER BY id",(id,))
              if (r['block'],r['layer']) in selected]
        if not rows:raise Problem('Nenhum bloco corresponde à seleção.')
        source=file['converted_path'] or file['path']
        metadata=json.loads(file['metadata'])
        expected=metadata.get('conversion',{}).get('sha256') if file['converted_path'] else file['sha256']
        try:source_sha=digest(source)
        except OSError as exc:raise Problem('CAD original indisponível. Confira a pasta de dados.') from exc
        if source_sha!=expected:raise Problem('O CAD original foi alterado. Reimporte ou vincule novamente o DXF antes de confirmar.')
        try:visible=visibility(source)
        except Exception as exc:raise Problem('Não foi possível verificar a visibilidade no CAD original. Confira o arquivo.') from exc
        masks=zones.load(db,id);eligible=[];reopen=[]
        counts=dict(selected=len(rows),hidden=0,outside_page=0,excluded_zones=0,rejected=0,
                    already_confirmed=0,reclassified=0,will_update=0,will_reopen=0)
        for row in rows:
            if row['status']=='rejected':counts['rejected']+=1;continue
            reason=None
            if not visible.get(row['source_key'],False):reason='hidden'
            elif not all(math.isfinite(row[k]) and 0<=row[k]<=1 for k in ('x','y')):reason='outside_page'
            elif zones.inside(masks,row['x'],row['y'],row['page']):reason='excluded_zones'
            if reason:
                counts[reason]+=1
                if row['status']=='confirmed':reopen.append((row,reason));counts['will_reopen']+=1
                continue
            same=row['status']=='confirmed' and row['category_id']==category
            if same:counts['already_confirmed']+=1
            else:
                counts['will_update']+=1
                if row['category_id'] and row['category_id']!=category:counts['reclassified']+=1
            eligible.append(row)
        frozen={'file':id,'version':file['version'],'category':category,'sources':sorted(selected),
                'marks':[(r['id'],r['version'],r['status'],r['category_id'],r['x'],r['y'],visible.get(r['source_key'])) for r in rows],
                'zones':masks,'sha256':file['sha256'],'source_sha256':source_sha}
        token=hmac.new(secret,json.dumps(frozen,sort_keys=True).encode(),hashlib.sha256).hexdigest()
        return file,category,eligible,reopen,counts,token

    @app.post('/api/v1/files/<id>/auto-count-cad/preview')
    def cad_preview(id):
        with connect(dbpath) as db:
            file,category,rows,reopen,counts,token=build(db,id,data())
        return jsonify(counts=counts,preview_token=token,eligible_ids=[r['id'] for r in rows],
                       category_id=category,file_id=id)

    @app.post('/api/v1/files/<id>/auto-count-cad')
    def cad_apply(id):
        body=data()
        with connect(dbpath) as db:
            db.execute('BEGIN IMMEDIATE')
            file,category,rows,reopen,counts,token=build(db,id,body)
            if not isinstance(body.get('preview_token'),str) or not hmac.compare_digest(body['preview_token'],token):
                raise Problem('A prévia está ausente ou mudou. Gere outra prévia antes de confirmar.',409)
            for row in rows:
                if row['status']=='confirmed' and row['category_id']==category:continue
                db.execute('UPDATE marks SET category_id=?,status=?,version=version+1,updated=? WHERE id=?',
                           (category,'confirmed',now(),row['id']))
                after=dict(db.execute('SELECT * FROM marks WHERE id=?',(row['id'],)).fetchone())
                audit(db,file['project_id'],'mark.update',row['id'],row,after)
            for row,reason in reopen:
                attrs=json.loads(row['attrs']);attrs['cad_review_reason']=reason
                db.execute("UPDATE marks SET status='pending',attrs=?,version=version+1,updated=? WHERE id=?",
                           (json.dumps(attrs,ensure_ascii=False),now(),row['id']))
                after=dict(db.execute('SELECT * FROM marks WHERE id=?',(row['id'],)).fetchone())
                audit(db,file['project_id'],'mark.update',row['id'],row,after)
            audit(db,file['project_id'],'auto.cad',id,after=dict(counts,category_id=category))
        return jsonify(confirmed=counts['will_update'],reopened=counts['will_reopen'],excluded_preserved=counts['rejected'],counts=counts)
