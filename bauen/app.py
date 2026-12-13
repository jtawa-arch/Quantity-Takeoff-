import hashlib
import io
import json
import math
import os
import re
import shutil
import sqlite3
import threading
import zipfile
from functools import wraps
from pathlib import Path
from flask import Flask, request, jsonify, send_file, render_template, g
from . import __version__, storage, zones
from .management import register as register_management
from .cad_review import register as register_cad
from .symbol_text import register as register_symbol_text
from .tasks import register as register_tasks, progress
from .quality import register as register_quality
from PIL import Image
from werkzeug.exceptions import HTTPException
from .db import connect, init, uid, now, audit, reference_symbols
from .scope import ACTIVE, Scope
from .importers import pdf_import, dxf_import, pdf_template_matches, convert_dwg, converter_status
from .vector_match import pdf_vector_matches, pdf_vector_geometry, pdf_match_geometries
from .hybrid_match import find_hybrid_matches, match_saved_symbol
from .match_merge import merge_new_matches
from .text_validation import default_rules, valid_pattern, valid_region, extract_labels, reconcile
from .graphics import render_detail
from .exports import payload, workbook
from .reference_corpus import sheets as reference_sheets, sheet_by_id, source_for, preview_for

class Problem(Exception):
    def __init__(self,message,status=400):self.message=message;self.status=status

def create_app(data_dir=None,disciplines=ACTIVE):
    app=Flask(__name__,static_folder='static',static_url_path='/static');scope=Scope(disciplines)
    root=Path(data_dir).expanduser().resolve() if data_dir else storage.default_data_dir().resolve()
    legacy=Path(__file__).resolve().parent.parent/'data'
    # One-time migration only when the destination is empty and a local legacy
    # data folder was deliberately carried alongside this package.
    if not data_dir and not os.environ.get('BAUEN_DATA_DIR') and legacy.resolve()!=root and (legacy/'quantitativos.sqlite3').is_file() and storage.is_empty(root):
        with storage.staged_import(legacy) as (stage,_):storage.install_stage(stage,root)
    root.mkdir(parents=True,exist_ok=True);(root/'files').mkdir(exist_ok=True)
    dbpath=root/'quantitativos.sqlite3'
    if dbpath.exists():
        with sqlite3.connect(dbpath) as old:
            needs_upgrade=('archived' not in {r[1] for r in old.execute('PRAGMA table_info(projects)')}
                           or not old.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='quality_ground_truth'").fetchone())
        old.close()
        if needs_upgrade:storage.create_backup(root)
    init(dbpath)
    app.config.update(MAX_CONTENT_LENGTH=100*1024*1024,TRUSTED_HOSTS=['localhost','127.0.0.1','[::1]'],
                      DB_PATH=dbpath,DATA_DIR=root,VERSION=__version__,SCOPE=scope)
    data_gate=threading.RLock()

    @app.before_request
    def guard():
        if request.method in ('POST','PUT','PATCH','DELETE') and request.headers.get('X-Bauen-Client')!='1':
            raise Problem('Requisição recusada. Utilize a interface local.',403)
        if request.path.startswith('/api/') and not ('/tasks' in request.path or request.path.endswith(('/detail','/drawing','/health'))):

            data_gate.acquire();g.data_gate_held=True

    @app.teardown_request
    def release_gate(error=None):
        if g.pop('data_gate_held',False):data_gate.release()


    @app.after_request
    def headers(response):
        response.headers['X-Content-Type-Options']='nosniff'
        response.headers['X-Frame-Options']='DENY'
        response.headers['Content-Security-Policy']="default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; script-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'self'"
        response.headers['Cache-Control']='no-store'
        return response

    @app.errorhandler(Problem)
    def problem(e):return jsonify(error=e.message),e.status

    @app.errorhandler(HTTPException)
    def http_error(e):return jsonify(error='Arquivo maior que 100 MB.' if e.code==413 else e.description),e.code

    @app.errorhandler(Exception)
    def unexpected(e):
        app.logger.exception('Falha interna')
        return jsonify(error='Não foi possível concluir. Consulte o terminal para o diagnóstico.'),500

    import_lock=threading.Lock()

    def serialized(fn):
        @wraps(fn)
        def wrapped(*args,**kwargs):
            # Never wait for the engine while holding the data gate.
            held=g.pop('data_gate_held',False)
            if held:data_gate.release()
            with import_lock:
                if held:data_gate.acquire();g.data_gate_held=True
                return fn(*args,**kwargs)
        return wrapped

    def data():
        body=request.get_json(silent=True)
        if not isinstance(body,dict):raise Problem('Objeto JSON obrigatório.')
        return body

    compute=register_tasks(app,data_gate,Problem,data)

    def text(value,label,maxlen=200):
        if not isinstance(value,str) or not value.strip() or len(value)>maxlen:raise Problem(f'{label}: preencha até {maxlen} caracteres.')
        return value.strip()

    def file_row(db,id,allow_removed=False):
        row=db.execute('SELECT * FROM files WHERE id=?',(id,)).fetchone()
        if not row:raise Problem('Arquivo não encontrado.',404)
        project_row(db,row['project_id'])
        if row['removed'] and not allow_removed:raise Problem('Planta removida do levantamento. Restaure em Gerenciar plantas.',410)
        return row

    def project_row(db,id,allow_archived=False):
        row=db.execute('SELECT * FROM projects WHERE id=?',(id,)).fetchone()
        if not row:raise Problem('Projeto não encontrado.',404)
        if row['archived'] and request.method in ('POST','PATCH','DELETE','PUT') and not allow_archived:
            raise Problem('Projeto arquivado. Restaure antes de alterar o levantamento.',409)
        return row

    def allowed_mark(db,row,status):
        if status!='rejected' and zones.inside(zones.load(db,row['file_id'],row['page']),row['x'],row['y']):
            raise Problem('Esta posição está em uma área excluída. Edite ou remova a área antes de reabrir/confirmar.',409)

    def parsed_file(row):
        item=dict(row);item['metadata']=json.loads(item['metadata']);item.pop('path');item.pop('converted_path');return item

    def save_marks(db,file_id,marks):
        for m in marks:
            db.execute('''INSERT INTO marks(id,file_id,page,x,y,category_id,source,source_key,block,layer,attrs,status,note,created,updated)
              VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',(uid(),file_id,m['page'],m['x'],m['y'],m.get('category_id'),m['source'],m['source_key'],m.get('block',''),m.get('layer',''),json.dumps(m.get('attrs',{}),ensure_ascii=False),m.get('status','pending'),m.get('note',''),now(),now()))

    def link_symbol_to_existing_text(db,file_id,page,proposals,category_id,width,height):
        """Quando o símbolo aparece DEPOIS do texto, reutiliza a posição.

        Não altera marcações manuais convencionais. Se a posição textual foi
        rejeitada pelo revisor, ela não poderá voltar por outra amostra.
        """
        text_marks=[dict(r) for r in db.execute(
            f"SELECT * FROM marks WHERE file_id=? AND page=? AND source='pdf-text' AND {scope.marks()}",(file_id,page))]
        if not text_marks:return proposals,0
        remaining=[];linked=0;used=set()
        for candidate in sorted(proposals,key=lambda p:p.get('score',0),reverse=True):
            near=[]
            for mark in text_marks:
                dist=math.hypot((candidate['x']-mark['x'])*width,
                                (candidate['y']-mark['y'])*height)
                if dist<=16:near.append((dist,mark))
            near.sort(key=lambda x:x[0])
            if not near:
                remaining.append(candidate);continue
            # Evita multiplicar contagem num conflito de associação.
            if (len(near)>1 and near[1][0]-near[0][0]<5) or near[0][1]['id'] in used:
                continue
            row=near[0][1];used.add(row['id'])
            if row['status']=='rejected':continue
            attrs=json.loads(row['attrs']);validation=attrs.get('nomenclature_validation',{})
            compatible=validation.get('compatible_categories',[validation.get('category_from_text',row['category_id']),row['category_id']])
            good=category_id in compatible
            validation.update(outcome='matched' if good else 'conflict',
                              symbol_category_id=category_id,review_required=not good)
            attrs['nomenclature_validation']=validation
            attrs['symbol_evidence']={'method':candidate.get('method','hybrid'),
                'score':candidate['score'],'distance_pt':round(near[0][0],2)}
            # Categoria genérica TM vira a categoria específica da simbologia;
            # não promove status pendente a confirmado automaticamente.
            updated_category=category_id if good and row['category_id']=='TEL-RJ45' else row['category_id']
            db.execute('UPDATE marks SET category_id=?,attrs=?,status=?,version=version+1,updated=? WHERE id=?',
                       (updated_category,json.dumps(attrs,ensure_ascii=False),
                        'pending' if not good else row['status'],now(),row['id']))
            linked+=1
        return remaining,linked

    def pilot_box(value):
        if not isinstance(value,dict): raise Problem('Selecione uma área da planta para o exemplo.')
        try: x,y,width,height=(float(value[key]) for key in ('x','y','width','height'))
        except (KeyError,TypeError,ValueError) as exc: raise Problem('Área do exemplo inválida.') from exc
        if not all(math.isfinite(v) for v in (x,y,width,height)) or width<.004 or height<.004 or x<0 or y<0 or x+width>1 or y+height>1:
            raise Problem('Desenhe um retângulo válido e justo em volta do símbolo.')
        return x,y,width,height

    def save_pilot_crop(file_id,image_name,label_id,box):
        x,y,width,height=box;source=root/'files'/file_id/image_name;folder=root/'files'/file_id/'pilot';folder.mkdir(exist_ok=True)
        with Image.open(source) as opened:
            image=opened.convert('RGB');W,H=image.size;pad=.18
            left=max(0,round((x-width*pad)*W));top=max(0,round((y-height*pad)*H));right=min(W,round((x+width*(1+pad))*W));bottom=min(H,round((y+height*(1+pad))*H))
            crop=image.crop((left,top,right,bottom));largest=max(crop.size)
            if largest<96:
                factor=96/largest;crop=crop.resize((round(crop.width*factor),round(crop.height*factor)),Image.Resampling.LANCZOS)
            crop.save(folder/f'{label_id}.png',optimize=True)
        return f'files/{file_id}/pilot/{label_id}.png'

    @app.get('/')
    def index():
        references=sum(entry['discipline'] in scope.disciplines for entry in reference_symbols())
        return render_template('index.html',version=__version__,disciplines=scope.disciplines,references=references)

    @app.get('/api/v1/health')
    def health():return jsonify(version=__version__,mode='local-single-user',dwg=converter_status())

    @app.get('/api/v1/projects')
    def projects():
        with connect(dbpath) as db:return jsonify([dict(r) for r in db.execute('SELECT * FROM projects '+('' if request.args.get('include_archived')=='1' else 'WHERE archived=0 ')+'ORDER BY created DESC')])

    @app.post('/api/v1/projects')
    def create_project():
        name=text(data().get('name'),'Nome');id=uid()
        with connect(dbpath) as db:
            db.execute('INSERT INTO projects(id,name,created) VALUES(?,?,?)',(id,name,now()));audit(db,id,'project.create',id,after={'name':name})
        return jsonify(id=id,name=name,archived=0,version=1),201

    @app.get('/api/v1/catalog')
    def catalog():
        with connect(dbpath) as db:return jsonify([dict(r) for r in db.execute(f'SELECT * FROM catalog WHERE id IN ({scope.categories}) ORDER BY discipline,name')])

    @app.post('/api/v1/catalog')
    def add_category():
        b=data();name=text(b.get('name'),'Equipamento');disc=b.get('discipline',scope.disciplines[0]);color=b.get('color','#2563eb')
        if disc not in scope.disciplines:raise Problem('Disciplina fora de uso. Use: '+', '.join(scope.disciplines)+'.')
        if not isinstance(color,str) or not re.fullmatch(r'#[0-9a-fA-F]{6}',color):raise Problem('Cor inválida.')
        id='CUSTOM-'+uid()[:12]
        with connect(dbpath) as db:db.execute('INSERT INTO catalog VALUES(?,?,?,?)',(id,disc,name,color))
        return jsonify(id=id),201

    def nomenclature_rules(db, project):
        """Padrões básicos + sobreposições deste projeto, só de equipamentos em uso."""
        overrides = {}
        for row in db.execute('SELECT * FROM nomenclature_rules WHERE project_id=?',(project,)):
            item = dict(row)
            item['active'] = bool(item['active'])
            item['compatible_categories'] = json.loads(item['compatible_categories'])
            overrides[item['pattern']] = item
        defaults = [dict(rule, id='default:'+rule['pattern'], active=rule.get('active',True)) for rule in default_rules()]
        rules = [overrides.pop(rule['pattern'], rule) for rule in defaults] + list(overrides.values())
        allowed = scope.ids(db)
        return [dict(rule, compatible_categories=[c for c in rule['compatible_categories'] if c in allowed])
                for rule in rules if rule['category_id'] in allowed]

    @app.get('/api/v1/projects/<id>/nomenclature-rules')
    def list_nomenclature_rules(id):
        with connect(dbpath) as db:
            project_row(db,id)
            return jsonify(nomenclature_rules(db,id))

    @app.post('/api/v1/projects/<id>/nomenclature-rules')
    def add_nomenclature_rule(id):
        b=data()
        try:
            pattern=valid_pattern(b.get('pattern'))
            category_id=text(b.get('category_id'),'Categoria',80)
            family=text(b.get('family'),'Família',40).upper()
            mode=b.get('port_mode','fixed');ports=b.get('port_value',0)
            if mode not in ('fixed','suffix') or type(ports)!=int or not 0<=ports<=96:
                raise ValueError('Configuração RJ-45 inválida.')
            if mode=='suffix' and not pattern.endswith('#'):
                raise ValueError('A quantidade pelo sufixo requer um padrão terminado em #.')
            compatible=b.get('compatible_categories',[category_id])
            if not isinstance(compatible,list) or len(compatible)>50 or not all(isinstance(x,str) for x in compatible):
                raise ValueError('Categorias compatíveis inválidas.')
            compatible=list(dict.fromkeys([category_id,*compatible]))
            active=b.get('active',True)
            if type(active)!=bool: raise ValueError('Estado da regra inválido.')
        except ValueError as exc:
            raise Problem(str(exc)) from exc
        with connect(dbpath) as db:
            project_row(db,id)
            missing=[c for c in compatible if not scope.category(db,c)]
            if missing:raise Problem('Categoria não cadastrada: '+missing[0])
            previous=db.execute('SELECT * FROM nomenclature_rules WHERE project_id=? AND pattern=?',(id,pattern)).fetchone()
            rule_id=previous['id'] if previous else uid()
            db.execute('''INSERT INTO nomenclature_rules
              (id,project_id,pattern,category_id,family,port_mode,port_value,compatible_categories,active,created)
              VALUES(?,?,?,?,?,?,?,?,?,?)
              ON CONFLICT(project_id,pattern) DO UPDATE SET category_id=excluded.category_id,
                family=excluded.family,port_mode=excluded.port_mode,port_value=excluded.port_value,
                compatible_categories=excluded.compatible_categories,active=excluded.active''',
                (rule_id,id,pattern,category_id,family,mode,ports,json.dumps(compatible),int(active),now()))
            audit(db,id,'nomenclature.rule',rule_id,before=dict(previous) if previous else None,
                after={'pattern':pattern,'category_id':category_id,
                'family':family,'port_mode':mode,'port_value':ports,'active':active})
        return jsonify(id=rule_id,pattern=pattern),201 if previous is None else 200

    @app.post('/api/v1/files/<id>/validate-nomenclature')
    @serialized
    def validate_nomenclature(id):
        """Segundo estágio explicitamente solicitado; nunca confirma só por OCR."""
        body=data()
        page=body.get('page')
        if type(page)!=int:raise Problem('Página inválida.')
        ocr=body.get('ocr','auto');color=body.get('color','magenta')
        if ocr not in ('auto','off') or color not in ('magenta','gray'):
            raise Problem('Modo de leitura de texto inválido.')
        if type(body.get('apply',False))!=bool:raise Problem('Opção de aplicação inválida.')
        try:region=valid_region(body.get('region'))
        except ValueError as exc:raise Problem(str(exc)) from exc
        with connect(dbpath) as db:
            file=file_row(db,id)
            pages=json.loads(file['metadata']).get('pages',[])
            if file['kind']!='pdf' or file['status']!='ready':raise Problem('Validação de nomenclatura exige PDF pronto.')
            if not 0<=page<len(pages):raise Problem('Página inválida.')
            rules=nomenclature_rules(db,file['project_id'])
            masks=zones.load(db,id,page)
            current=zones.outside(masks,[dict(m) for m in db.execute(f'SELECT * FROM marks WHERE file_id=? AND page=? AND {scope.marks()}',(id,page))],page)
            for mark in current:mark['attrs']=json.loads(mark['attrs'])
        if not [r for r in rules if r.get('active')]:raise Problem('Cadastre ao menos uma nomenclatura ativa no projeto.')
        source=Path(file['path'])
        preview=root/'files'/id/pages[page].get('image','')
        try:
            with compute(12,'Lendo nomenclaturas e símbolos…',sources=[(source,file['sha256'])]):
                labels,warnings,(width,height)=extract_labels(source,page,preview,rules,region,ocr,color)
            excluded_labels=len(labels)-len(zones.outside(masks,labels,page))
            labels=zones.outside(masks,labels,page)
            decisions=reconcile(labels,current,width,height)
        except ValueError as exc:raise Problem(str(exc)) from exc
        counts={name:sum(d['outcome']==name for d in decisions) for name in
                ('matched','conflict','text_only','ambiguous','existing_text')}
        applied={'text_pending':0,'annotated':0,'conflicts_reopened':0,'duplicate_suppressed':counts['existing_text']}
        if body.get('apply',False):
            with connect(dbpath) as db:
                # O banco registra revisões anteriores: nenhum rejeitado é recriado.
                for entry in decisions:
                    outcome=entry['outcome']
                    if outcome in ('matched','conflict'):
                        row=db.execute('SELECT * FROM marks WHERE id=? AND file_id=?',(entry['mark_id'],id)).fetchone()
                        if not row:continue
                        attrs=json.loads(row['attrs'])
                        attrs['nomenclature_validation']={
                            'code':entry['code'],'source':entry['origin'],'confidence':entry['confidence'],
                            'points_rj45':entry['points_rj45'],'outcome':outcome,
                            'category_from_text':entry['category_id'],'family':entry['family'],
                            'distance_pt':entry['distance_pt'],'review_required':outcome=='conflict'}
                        new_status='pending' if outcome=='conflict' else row['status']
                        db.execute('UPDATE marks SET attrs=?,status=?,version=version+1,updated=? WHERE id=?',
                                   (json.dumps(attrs,ensure_ascii=False),new_status,now(),row['id']))
                        applied['annotated']+=1
                        if outcome=='conflict' and row['status']=='confirmed':applied['conflicts_reopened']+=1
                    elif outcome=='text_only':
                        # Proteção trans-categoria (inclui descartes manuais).
                        nearby=db.execute(f'''SELECT id FROM marks WHERE file_id=? AND page=?
                          AND abs(x-?)<? AND abs(y-?)<? AND {scope.marks()}''',
                          (id,page,entry['x'],12/width,entry['y'],12/height)).fetchall()
                        if nearby:
                            applied['duplicate_suppressed']+=1
                            continue
                        key=f"pdf-text:{page}:{entry['pattern']}:{round(entry['x']*width/8)}:{round(entry['y']*height/8)}"
                        record={'page':page,'x':entry['x'],'y':entry['y'],
                                'category_id':entry['category_id'],'source':'pdf-text','source_key':key,
                                'attrs':{'nomenclature_validation':{'code':entry['code'],
                                    'source':entry['origin'],'confidence':entry['confidence'],
                                    'points_rj45':entry['points_rj45'],'family':entry['family'],
                                    'compatible_categories':entry['compatible_categories'],
                                    'outcome':'text_only','review_required':True},
                                    'positions':1,'points_rj45':entry['points_rj45']},
                                'status':'pending','note':'Identificado somente por texto; revisar no desenho.'}
                        save_marks(db,id,[record])
                        applied['text_pending']+=1
                audit(db,file['project_id'],'nomenclature.validate',id,
                      after={'page':page,'found':len(decisions),'counts':counts,'applied':applied,
                             'region':region,'ocr':ocr,'color':color})
        # A resposta oferece prévia legível inclusive sem gravar novos itens.
        return jsonify(page=page,region=region,counts=counts,applied=applied,
                       labels=decisions[:600],
                       total_labels=len(decisions),warnings=warnings,
                       excluded_zones=excluded_labels,dry_run=not body.get('apply',False))

    @app.get('/api/v1/projects/<id>/files')
    def files(id):
        with connect(dbpath) as db:
            project_row(db,id)
            return jsonify([parsed_file(r) for r in db.execute('SELECT * FROM files WHERE project_id=? '+('' if request.args.get('include_removed')=='1' else 'AND removed=0 ')+'ORDER BY created',(id,))])

    @app.get('/api/v1/reference-sheets')
    def bundled_reference_sheets():
        """Pranchas entregues como referência, sem gabaritos certificados."""
        return jsonify(reference_sheets())

    @app.get('/api/v1/reference-sheets/<sheet_id>/preview')
    def bundled_sheet_preview(sheet_id):
        sheet=sheet_by_id(sheet_id)
        if not sheet:raise Problem('Prancha de referência não encontrada.',404)
        preview=preview_for(sheet)
        if not preview.is_file():raise Problem('Prévia indisponível.',404)
        return send_file(preview,mimetype='image/jpeg')

    @app.post('/api/v1/projects/<project>/reference-sheets/<sheet_id>/import')
    @serialized
    def import_reference_sheet(project,sheet_id):
        """Importação voluntária; a cópia não cria nem confirma marcações."""
        sheet=sheet_by_id(sheet_id)
        if not sheet:raise Problem('Prancha de referência não encontrada.',404)
        source=source_for(sheet)
        if not source.is_file():raise Problem('Arquivo do acervo indisponível.',404)
        digest=hashlib.sha256(source.read_bytes()).hexdigest()
        if digest!=sheet['sha256']:
            raise Problem('Acervo alterado: a soma SHA-256 não coincide com o manifesto.',409)
        with connect(dbpath) as db:
            project_row(db,project)
            existing=db.execute('SELECT id FROM files WHERE project_id=? AND sha256=?',(project,digest)).fetchone()
            if existing:raise Problem('Esta prancha já está neste projeto. Se foi removida, restaure em Gerenciar plantas.',409)
        id=uid();folder=root/'files'/id;folder.mkdir()
        copy=folder/'original.pdf'
        try:
            shutil.copy2(source,copy)
            meta,marks=pdf_import(copy,folder)
            meta['reference_origin']={
                'sheet_id':sheet['id'],'project':sheet['project'],
                'revision':sheet['revision'],'sha256':digest,
                'validated_quantities':False,'training_labels':False,
                'warning':'Prancha de referência: valide legenda, equipamentos e ocorrências antes de quantificar.'}
            with connect(dbpath) as db:
                db.execute('INSERT INTO files(id,project_id,name,kind,sha256,path,converted_path,status,metadata,created) VALUES(?,?,?,?,?,?,?,?,?,?)',
                    (id,project,sheet['filename'],'pdf',digest,str(copy),None,'ready',json.dumps(meta,ensure_ascii=False),now()))
                save_marks(db,id,marks)
                audit(db,project,'reference_sheet.import',id,after={'sheet_id':sheet['id'],'sha256':digest,'candidates':len(marks)})
            return jsonify(id=id,status='ready',candidates=len(marks),source='biblioteca_pranchas'),201
        except Exception as exc:
            shutil.rmtree(folder,ignore_errors=True)
            if isinstance(exc,Problem):raise
            if isinstance(exc,sqlite3.IntegrityError):raise Problem('Arquivo já importado.',409) from exc
            raise Problem(f'Não foi possível importar a prancha: {str(exc)[:200]}') from exc

    @app.post('/api/v1/projects/<project>/files')
    @serialized
    def upload(project):
        upload=request.files.get('file')
        if not upload or not upload.filename:raise Problem('Selecione PDF, DWG ou DXF.')
        name=upload.filename.replace('\\','/').split('/')[-1][:200];kind=Path(name).suffix.lower().lstrip('.')
        if kind not in ('pdf','dwg','dxf'):raise Problem('Formato permitido: PDF, DWG ou DXF.')
        with connect(dbpath) as db:project_row(db,project)
        id=uid();folder=root/'files'/id;folder.mkdir();source=folder/f'original.{kind}';upload.save(source)
        digest=hashlib.sha256(source.read_bytes()).hexdigest()
        try:
            with connect(dbpath) as db:
                existing=db.execute('SELECT id FROM files WHERE project_id=? AND sha256=?',(project,digest)).fetchone()
                if existing:raise Problem('Este arquivo já está no projeto. Reutilize o existente ou restaure a planta em Gerenciar plantas.',409)
            converted=None;status='ready';marks=[]
            if kind=='pdf':meta,marks=pdf_import(source,folder)
            elif kind=='dxf':meta,marks=dxf_import(source,folder)
            else:
                if not source.read_bytes()[:6].startswith(b'AC10'):raise Problem('Cabeçalho DWG inválido. Confira o arquivo original.')
                try:
                    converted=folder/'converted.dxf';provenance=convert_dwg(source,converted)
                    meta,marks=dxf_import(converted,folder);meta['conversion']=provenance
                    meta['conversion']['sha256']=hashlib.sha256(converted.read_bytes()).hexdigest()
                except Exception as e:
                    status='awaiting_conversion';converted=None
                    meta={'pages':[],'layers':[],'warnings':[str(e)],'conversion':{'validated':False}}
            with connect(dbpath) as db:
                db.execute('INSERT INTO files(id,project_id,name,kind,sha256,path,converted_path,status,metadata,created) VALUES(?,?,?,?,?,?,?,?,?,?)',(id,project,name,kind,digest,str(source),str(converted) if converted else None,status,json.dumps(meta,ensure_ascii=False),now()))
                save_marks(db,id,marks);audit(db,project,'file.import',id,after={'name':name,'sha256':digest,'candidates':len(marks),'status':status})
            return jsonify(id=id,status=status,candidates=len(marks)),201
        except Exception as exc:
            shutil.rmtree(folder,ignore_errors=True)
            if isinstance(exc,Problem):raise
            if isinstance(exc,sqlite3.IntegrityError):raise Problem('Arquivo já importado.',409) from exc
            raise Problem(f'Não foi possível ler o arquivo: {str(exc)[:220]}') from exc

    @app.post('/api/v1/files/<id>/converted')
    @serialized
    def attach_conversion(id):
        upload=request.files.get('file')
        if not upload or Path(upload.filename or '').suffix.lower()!='.dxf':raise Problem('Selecione o DXF gerado pelo conversor.')
        with connect(dbpath) as db:
            row=file_row(db,id)
            if row['kind']!='dwg' or row['status']!='awaiting_conversion':raise Problem('Este arquivo não aguarda conversão.',409)
        folder=root/'files'/id;path=folder/'converted.dxf';upload.save(path)
        try:meta,marks=dxf_import(path,folder)
        except Exception as e:
            path.unlink(missing_ok=True);raise Problem(f'DXF inválido: {str(e)[:200]}') from e
        meta['conversion']={'tool':'Conversão externa informada pelo usuário','validated':True,
          'validation_scope':'Leitura e auditoria DXF; equivalência ao DWG deve ser conferida visualmente.',
          'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
        with connect(dbpath) as db:
            current=file_row(db,id)
            if current['status']!='awaiting_conversion':raise Problem('Conversão já vinculada.',409)
            db.execute('UPDATE files SET status=?,metadata=?,converted_path=?,version=version+1 WHERE id=?',('ready',json.dumps(meta,ensure_ascii=False),str(path),id))
            save_marks(db,id,marks);audit(db,row['project_id'],'dwg.attach_conversion',id,after=meta['conversion'])
        return jsonify(id=id,candidates=len(marks))

    @app.get('/api/v1/files/<id>/pages/<int:page>/svg')
    def page_svg(id,page):
        with connect(dbpath) as db:row=file_row(db,id)
        pages=json.loads(row['metadata']).get('pages',[])
        if page<0 or page>=len(pages):raise Problem('Página inexistente.',404)
        name=pages[page].get('svg')
        if not name: raise Problem('Esta página usa imagem otimizada. Use a rota drawing.',404)
        return send_file(root/'files'/id/name,mimetype='image/svg+xml')

    @app.get('/api/v1/files/<id>/pages/<int:page>/drawing')
    def page_drawing(id,page):
        with connect(dbpath) as db:row=file_row(db,id)
        pages=json.loads(row['metadata']).get('pages',[])
        if page<0 or page>=len(pages):raise Problem('Página inexistente.',404)
        page_data=pages[page];name=page_data.get('image') or page_data.get('svg')
        if not name: raise Problem('Representação visual indisponível.',404)
        mimetype='image/png' if name.lower().endswith('.png') else 'image/svg+xml'
        return send_file(root/'files'/id/name,mimetype=mimetype)

    @app.get('/api/v1/files/<id>/pages/<int:page>/detail')
    def page_detail(id,page):
        with connect(dbpath) as db:row=file_row(db,id)
        pages=json.loads(row['metadata']).get('pages',[])
        if page>=len(pages):raise Problem('Página inexistente.',404)
        if row['kind']!='pdf':raise Problem('Detalhe disponível para PDF.',400)
        try:
            png,bounds,dimensions=render_detail(row['path'],page,
                {k:request.args.get(k) for k in ('x','y','width','height')},request.args.get('scale',2))
        except (ValueError,TypeError) as exc:raise Problem(str(exc)) from exc
        response=send_file(io.BytesIO(png),mimetype='image/png')
        response.headers['X-Bauen-Bounds']=','.join(str(v) for v in bounds)
        response.headers['X-Bauen-Pixels']=','.join(str(v) for v in dimensions)
        return response

    @app.get('/api/v1/files/<id>/marks')
    def marks(id):
        with connect(dbpath) as db:
            file_row(db,id);rows=[dict(r) for r in db.execute(f'SELECT * FROM marks WHERE file_id=? AND {scope.marks()} ORDER BY created,id',(id,))]
        for r in rows:r['attrs']=json.loads(r['attrs'])
        return jsonify(rows)

    @app.get('/api/v1/files/<id>/auto-sources')
    def auto_sources(id):
        with connect(dbpath) as db:
            file_row(db,id)
            rows=[dict(r) for r in db.execute(f'''SELECT block,layer,count(*) AS candidates,
                sum(status='confirmed') AS confirmed,sum(status='rejected') AS rejected
                FROM marks WHERE file_id=? AND source='cad' AND {scope.marks()}
                GROUP BY block,layer ORDER BY candidates DESC,block,layer''',(id,))]
        return jsonify(rows)


    def save_symbol_sample(db, current_file, file_id, page, category_id, template):
        """A teaching sample is useful even if its page has a single occurrence."""
        try:
            bbox={k:float(template[k]) for k in ('x','y','width','height')}
        except (KeyError,TypeError,ValueError) as exc:
            raise Problem('Retângulo da amostra inválido.') from exc
        x,y,w,h=(bbox[k] for k in ('x','y','width','height'))
        if not all(math.isfinite(v) for v in (x,y,w,h)) or not (x>=0 and y>=0 and w>0 and h>0 and x+w<=1 and y+h<=1):
            raise Problem('Retângulo da amostra fora da página.')
        previous=db.execute("SELECT 1 FROM symbol_templates WHERE project_id=? AND file_id=? AND page=? AND category_id=? AND abs(x-?)<0.0001 AND abs(y-?)<0.0001",
            (current_file['project_id'],file_id,page,category_id,x,y)).fetchone()
        if previous:return False
        db.execute("INSERT INTO symbol_templates VALUES(?,?,?,?,?,?,?,?,?,?)",
            (uid(),current_file['project_id'],file_id,page,category_id,x,y,w,h,now()))
        return True

    @app.post('/api/v1/files/<id>/auto-count-pdf')
    @serialized
    def auto_count_pdf(id):
        body=data();category_id=body.get('category_id');page=body.get('page');template=body.get('template');min_score=body.get('min_score',.86);region=body.get('region')
        with connect(dbpath) as db:
            file=file_row(db,id);pages=json.loads(file['metadata']).get('pages',[])
            if file['kind']!='pdf' or file['status']!='ready': raise Problem('A contagem por amostra está disponível para PDF pronto.')
            if type(page)!=int or not 0<=page<len(pages): raise Problem('Página inválida.')
            if not scope.category(db,category_id): raise Problem('Selecione um equipamento válido.')
            image_name=pages[page].get('image')
            if not image_name: raise Problem('A imagem da página não está disponível. Reimporte o PDF nesta versão.')
        try:
            # A geometria vetorial do PDF original preserva os símbolos pequenos,
            # mesmo quando o PNG de visualização reduz sua resolução.
            original=root/'files'/id/'original.pdf'
            if not original.is_file(): original=Path(file['path'])
            with compute(10,'Comparando geometria e imagem…',sources=[(original,file['sha256'])]):
                matches,diagnostics=find_hybrid_matches(original,page,root/'files'/id/image_name,template,min_score,region)
            with connect(dbpath) as maskdb:masks=zones.load(maskdb,id,page)
            diagnostics['excluded_zones']=len(matches)-len(zones.outside(masks,matches,page))
            matches=zones.outside(masks,matches,page)
            recognition='híbrido (vetor + imagem)'
        except ValueError as exc: raise Problem(str(exc)) from exc
        if not matches:
            # Uma amostra ruim não pode apagar um levantamento já corrigido.
            with connect(dbpath) as db:
                retained=db.execute("SELECT COUNT(*) FROM marks WHERE file_id=? AND page=? AND category_id=? AND source='pdf-auto'",(id,page,category_id)).fetchone()[0]
                saved=save_symbol_sample(db,file,id,page,category_id,template) if body.get('save_template') else False
            return jsonify(found=0,confirmed=0,pending=0,replaced=0,
                           existing_retained=retained,retained_previous=True,method=recognition,
                           diagnostics=diagnostics,sample_saved=saved)
        fingerprint=hashlib.sha256(json.dumps({'template':template,'min_score':min_score,'region':region,'method':recognition},sort_keys=True).encode()).hexdigest()[:12]
        with connect(dbpath) as db:
            file=file_row(db,id)
            # NOVO: várias amostras da mesma categoria se complementam. Não apaga
            # marcações anteriores, confirmações nem exclusões já revisadas.
            old=[dict(r) for r in db.execute("SELECT * FROM marks WHERE file_id=? AND page=? AND category_id=? AND source='pdf-auto'",(id,page,category_id))]
            manual=[dict(m) for m in db.execute("SELECT x,y,status FROM marks WHERE file_id=? AND page=? AND category_id=? AND source NOT IN ('pdf-auto','pdf-text')",(id,page,category_id))]
            accepted,suppressed=merge_new_matches(matches,old,manual,
                        pages[page]['width'],pages[page]['height'],template)
            accepted,linked=link_symbol_to_existing_text(db,id,page,accepted,category_id,
                        pages[page]['width'],pages[page]['height'])
            records=[{'page':page,'x':match['x'],'y':match['y'],'category_id':category_id,'source':'pdf-auto',
                'source_key':f'pdf-auto:{page}:{category_id}:{fingerprint}:{number}',
                'attrs':{'score':match['score'],'raw_similarity':match['raw_similarity'],
                    'shape':match['shape'],'angle':match['angle'],'scale':match['scale'],
                    'template':template,'min_score':min_score,'region':region,'method':match.get('method',recognition),
                    'matched_paths':match.get('matched_paths'),'sample_paths':match.get('sample_paths'),
                    'evidence':match.get('evidence',[]),'review_required':match.get('review_required',True),
                    'review_reason':match.get('review_reason'),
                    'sample_chromatic':match.get('sample_chromatic',False),
                    'engine':match.get('engine'),'context_precision':match.get('context_precision'),
                    'geometry_error_pt':match.get('geometry_error_pt')},
                # Candidatos novos e tolerantes exigem inspeção antes de entrar
                # como equipamentos confirmados no quantitativo exportado.
                'status':'pending' if match.get('review_required',True) else 'confirmed'}
                for number,match in enumerate(accepted)]
            save_marks(db,id,records)
            sample_saved=save_symbol_sample(db,file,id,page,category_id,template) if body.get('save_template') else False
            confirmed=sum(m['status']=='confirmed' for m in records)
            pending=len(records)-confirmed
            audit(db,file['project_id'],'auto.pdf',id,after={
                'category_id':category_id,'page':page,'new':len(records),'confirmed':confirmed,
                'pending':pending,'existing_retained':len(old),'suppressed':suppressed,
                'linked_to_text':linked,
                'min_score':min_score,'region':region})
        return jsonify(found=len(records),confirmed=confirmed,pending=pending,replaced=0,
                       existing_retained=len(old),suppressed=suppressed,linked_to_text=linked,
                       excluded_preserved=sum(m['status']=='rejected' for m in old),
                       min_score=min_score,method=recognition,diagnostics=diagnostics,
                       sample_saved=sample_saved)

    @app.get('/api/v1/projects/<id>/templates')
    def saved_templates(id):
        with connect(dbpath) as db:
            project_row(db,id)
            rows=db.execute(f"""SELECT t.*,f.name AS file_name,c.name AS category_name,c.discipline
              FROM symbol_templates t JOIN files f ON f.id=t.file_id
              JOIN catalog c ON c.id=t.category_id WHERE t.project_id=? AND f.removed=0 AND c.id IN ({scope.categories})
              ORDER BY c.discipline,c.name,t.created""",(id,)).fetchall()
        return jsonify([dict(row) for row in rows])

    @app.delete('/api/v1/projects/<id>/templates/<template_id>')
    def delete_symbol_template(id,template_id):
        with connect(dbpath) as db:
            project_row(db,id)
            item=db.execute('SELECT * FROM symbol_templates WHERE id=? AND project_id=?',
                            (template_id,id)).fetchone()
            if not item:raise Problem('Amostra não encontrada.',404)
            db.execute('DELETE FROM symbol_templates WHERE id=?',(template_id,))
            audit(db,id,'symbol_template.delete',template_id,before=dict(item))
        return jsonify(deleted=True)

    @app.post('/api/v1/projects/<id>/templates/run')
    @serialized
    def run_symbol_templates(id):
        b=data(); ids=b.get('template_ids'); target_id=b.get('file_id');page_number=b.get('page')
        if not isinstance(ids,list) or not 1<=len(ids)<=60 or not all(isinstance(i,str) and len(i)<=80 for i in ids):
            raise Problem('Selecione de 1 a 60 modelos por execução.')
        ids=list(dict.fromkeys(ids))
        if type(page_number)!=int:raise Problem('Página inválida.')
        with connect(dbpath) as db:
            project_row(db,id);target=file_row(db,target_id)
            if target['project_id']!=id or target['kind']!='pdf' or target['status']!='ready':
                raise Problem('Selecione um PDF pronto pertencente ao projeto.')
            target_pages=json.loads(target['metadata']).get('pages',[])
            if not 0<=page_number<len(target_pages):raise Problem('Página fora do arquivo.')
            placeholders=','.join('?' for _ in ids)
            rows=db.execute(f'SELECT * FROM symbol_templates WHERE project_id=? AND id IN ({placeholders}) AND category_id IN ({scope.categories})',
                            (id,*ids)).fetchall()
            if len(rows)!=len(ids):raise Problem('Uma das amostras não pertence ao projeto.')
            models=[dict(row) for row in rows]
            origins={row['file_id']:file_row(db,row['file_id']) for row in models}
        root_file=root/'files'/target_id/'original.pdf'
        if not root_file.is_file():root_file=Path(target['path'])
        with compute(8,'Preparando biblioteca de símbolos…',sources=[(f['path'],f['sha256']) for f in [target,*origins.values()]]):
            target_geometry=pdf_vector_geometry(root_file,page_number)
            geometries={(target_id,page_number):target_geometry}
            target_image=root/'files'/target_id/target_pages[page_number]['image']
            computed=[]
            for index,model in enumerate(models):
                progress(10+int(80*index/len(models)),f'Comparando amostra {index+1} de {len(models)}…')
                origin=origins[model['file_id']]
                origin_path=root/'files'/model['file_id']/'original.pdf'
                if not origin_path.is_file():origin_path=Path(origin['path'])
                key=(model['file_id'],model['page'])
                if key not in geometries:
                    geometries[key]=pdf_vector_geometry(origin_path,model['page'])
                bbox={field:model[field] for field in ('x','y','width','height')}
                origin_pages=json.loads(origin['metadata']).get('pages',[])
                origin_image=root/'files'/model['file_id']/origin_pages[model['page']]['image']
                candidates=match_saved_symbol(geometries[key],bbox,target_geometry,
                                               origin_image,target_image)
                computed.append((model,candidates,bbox))
        total=0;pending=0;per_type=[]
        with connect(dbpath) as db:
            for model,candidates,bbox in computed:
                candidates=zones.outside(zones.load(db,target_id,page_number),candidates,page_number)
                old=[dict(r) for r in db.execute(
                    "SELECT * FROM marks WHERE file_id=? AND page=? AND category_id=? AND source='pdf-auto'",
                    (target_id,page_number,model['category_id']))]
                manual=[dict(r) for r in db.execute(
                    "SELECT x,y,status FROM marks WHERE file_id=? AND page=? AND category_id=? AND source NOT IN ('pdf-auto','pdf-text')",
                    (target_id,page_number,model['category_id']))]
                accepted,suppressed=merge_new_matches(candidates,old,manual,
                    target_pages[page_number]['width'],target_pages[page_number]['height'],bbox)
                accepted,linked=link_symbol_to_existing_text(db,target_id,page_number,accepted,model['category_id'],
                    target_pages[page_number]['width'],target_pages[page_number]['height'])
                records=[{'page':page_number,'x':m['x'],'y':m['y'],'category_id':model['category_id'],
                          'source':'pdf-auto',
                          'source_key':f"pdf-library:{page_number}:{model['id']}:{n}",
                          'attrs':{'score':m['score'],'raw_similarity':m['raw_similarity'],
                                       'method':m.get('method','hybrid-template'),'sample_template_id':model['id'],
                                       'evidence':m.get('evidence',[]),
                                       'matched_paths':m.get('matched_paths'),'sample_paths':m.get('sample_paths'),
                                       'engine':m.get('engine'),'angle':m.get('angle'),'scale':m.get('scale'),
                                       'context_precision':m.get('context_precision'),'geometry_error_pt':m.get('geometry_error_pt')},
                          'status':'pending'} for n,m in enumerate(accepted)]
                save_marks(db,target_id,records)
                audit(db,id,'auto.pdf.templates',target_id,after={
                    'model':model['id'],'page':page_number,'new':len(records),
                    'discarded_or_previous':suppressed,'linked_to_text':linked})
                total+=len(records);pending+=len(records)
                per_type.append({'category_id':model['category_id'],'template_id':model['id'],
                                 'candidates':len(candidates),'new':len(records),
                                 'vector':sum('vector' in m.get('evidence',[]) for m in candidates),
                                 'raster':sum('raster' in m.get('evidence',[]) for m in candidates)})
        return jsonify(found=total,pending=pending,processed=len(models),per_type=per_type)

    @app.post('/api/v1/files/<id>/marks')
    def mark(id):
        b=data()
        with connect(dbpath) as db:
            row=file_row(db,id);pages=json.loads(row['metadata']).get('pages',[])
            page=b.get('page');x=b.get('x');y=b.get('y');cat=b.get('category_id')
            if type(page)!=int or not 0<=page<len(pages):raise Problem('Página inválida.')
            if any(type(v) not in (float,int) or not math.isfinite(v) or not 0<=v<=1 for v in [x,y]):raise Problem('Marque um ponto dentro da planta.')
            if not scope.category(db,cat):raise Problem('Selecione um equipamento.')
            if zones.inside(zones.load(db,id,page),x,y):raise Problem('Esta posição está em uma área excluída.',409)
            duplicate=db.execute('SELECT id FROM marks WHERE file_id=? AND page=? AND category_id=? AND abs(x-?)<0.001 AND abs(y-?)<0.001 AND status!=?',(id,page,cat,x,y,'rejected')).fetchone()
            if duplicate:raise Problem('Já existe uma marcação deste equipamento neste ponto.',409)
            status=b.get('status','pending')
            if status not in ('pending','confirmed'):raise Problem('Estado inválido para uma nova marcação.')
            key='manual:'+uid();m={'page':page,'x':x,'y':y,'category_id':cat,'source':'manual','source_key':key,'status':status}
            save_marks(db,id,[m]);created=db.execute('SELECT * FROM marks WHERE file_id=? AND source_key=?',(id,key)).fetchone()
            audit(db,row['project_id'],'mark.create',created['id'],after=dict(created))
        return jsonify(dict(created)),201

    @app.patch('/api/v1/marks')
    def update_marks():
        b=data();changes=b.get('changes');updates=b.get('updates')
        if not isinstance(changes,list) or not 0<len(changes)<=30000 or not isinstance(updates,dict):raise Problem('Seleção inválida.')
        allowed={'category_id','status','note'}
        if not updates or set(updates)-allowed:raise Problem('Campos de edição inválidos.')
        if 'status' in updates and updates['status'] not in ('pending','confirmed','rejected'):raise Problem('Estado inválido.')
        if 'note' in updates and (not isinstance(updates['note'],str) or len(updates['note'])>2000):raise Problem('Observação limitada a 2.000 caracteres.')
        with connect(dbpath) as db:
            if 'category_id' in updates and not scope.category(db,updates['category_id']):raise Problem('Equipamento inválido.')
            for item in changes:
                if not isinstance(item,dict):raise Problem('Seleção inválida.')
                row=db.execute(f"SELECT m.*,f.project_id FROM marks m JOIN files f ON f.id=m.file_id WHERE m.id=? AND {scope.marks('m.category_id')}",(item.get('id'),)).fetchone()
                if not row:raise Problem('Marcação não encontrada.',404)
                file_row(db,row['file_id'])
                if row['version']!=item.get('version'):raise Problem('Dados alterados em outra aba. Atualize e tente novamente.',409)
                after=dict(row);after.update(updates)
                allowed_mark(db,row,after['status'])
                if after['status']=='confirmed' and not after['category_id']:raise Problem('Classifique o equipamento antes de confirmar.')
                db.execute('UPDATE marks SET '+','.join(f'{k}=?' for k in updates)+',version=version+1,updated=? WHERE id=?',[*updates.values(),now(),row['id']])
                audit(db,row['project_id'],'mark.update',row['id'],dict(row),after)
        return jsonify(updated=len(changes))

    @app.post('/api/v1/files/<id>/restore-marks')
    def restore_marks(id):
        changes=data().get('changes')
        if not isinstance(changes,list) or not 0<len(changes)<=30000:raise Problem('Histórico inválido.')
        allowed={'category_id','status','note'};seen=set();restored=[]
        with connect(dbpath) as db:
            db.execute('BEGIN IMMEDIATE')
            file=file_row(db,id)
            for item in changes:
                if not isinstance(item,dict) or not isinstance(item.get('id'),str) or item['id'] in seen:raise Problem('Marcação repetida ou inválida.')
                seen.add(item['id']);values=item.get('values');expected=item.get('expected')
                if not isinstance(values,dict) or not values or set(values)-allowed or not isinstance(expected,dict) or set(expected)!=set(values):raise Problem('Campos do histórico inválidos.')
                if 'status' in values and values['status'] not in ('pending','confirmed','rejected'):raise Problem('Estado inválido.')
                if 'note' in values and (not isinstance(values['note'],str) or len(values['note'])>2000):raise Problem('Observação inválida.')
                if 'category_id' in values and values['category_id'] is not None and not scope.category(db,values['category_id']):raise Problem('Equipamento inválido.')
                row=db.execute(f'SELECT * FROM marks WHERE id=? AND file_id=? AND {scope.marks()}',(item['id'],id)).fetchone()
                if not row:raise Problem('Marcação não encontrada nesta planta.',404)
                if row['version']!=item.get('version') or any(row[k]!=v for k,v in expected.items()):raise Problem('A marcação mudou após esta ação. Reabra a planta e confira antes de desfazer.',409)
                after=dict(row);after.update(values)
                allowed_mark(db,row,after['status'])
                if after['status']=='confirmed' and not after['category_id']:raise Problem('Classifique o equipamento antes de confirmar.')
                # Restoring a previously rejected point must not duplicate a newer count.
                if row['status']=='rejected' and after['status']!='rejected':
                    duplicate=db.execute("SELECT id FROM marks WHERE file_id=? AND page=? AND category_id=? AND abs(x-?)<0.001 AND abs(y-?)<0.001 AND status!='rejected' AND id!=?",(id,row['page'],after['category_id'],row['x'],row['y'],row['id'])).fetchone()
                    if duplicate:raise Problem('Já existe outro ponto deste equipamento na posição. A ação foi cancelada.',409)
                db.execute('UPDATE marks SET '+','.join(f'{k}=?' for k in values)+',version=version+1,updated=? WHERE id=?',[*values.values(),now(),row['id']])
                current=dict(db.execute('SELECT * FROM marks WHERE id=?',(row['id'],)).fetchone())
                audit(db,file['project_id'],'mark.update',row['id'],dict(row),current)
                current['attrs']=json.loads(current['attrs']);restored.append(current)
        return jsonify(marks=restored)

    @app.post('/api/v1/projects/<project>/save')
    def save_project(project):
        with connect(dbpath) as db:
            project_row(db,project)
            saved_at=now()
            count=db.execute(f"SELECT COUNT(*) FROM marks m JOIN files f ON f.id=m.file_id WHERE f.project_id=? AND {scope.marks('m.category_id')}",(project,)).fetchone()[0]
            audit(db,project,'project.save',project,after={'saved_at':saved_at,'marks':count})
        return jsonify(saved_at=saved_at,marks=count)

    @app.post('/api/v1/files/<id>/pilot-labels')
    @serialized
    def add_pilot_label(id):
        body=data();category_id=body.get('category_id');label=body.get('label');page=body.get('page');box=pilot_box(body.get('box'))
        if label not in ('positive','negative'): raise Problem('Rótulo do piloto inválido.')
        with connect(dbpath) as db:
            file=file_row(db,id);pages=json.loads(file['metadata']).get('pages',[])
            if file['kind']!='pdf' or file['status']!='ready': raise Problem('O piloto de visão usa uma página PDF pronta.')
            if type(page)!=int or not 0<=page<len(pages): raise Problem('Página inválida.')
            if not scope.category(db,category_id): raise Problem('Selecione um equipamento válido.')
            image_name=pages[page].get('image')
            if not image_name: raise Problem('Imagem da página indisponível. Reimporte o PDF nesta versão.')
            total=db.execute('SELECT count(*) total FROM pilot_labels WHERE project_id=?',(file['project_id'],)).fetchone()['total']
            if total>=5000: raise Problem('Limite de 5.000 exemplos no piloto. Exporte e inicie uma base treinada.')
            label_id=uid();crop_path=save_pilot_crop(id,image_name,label_id,box)
            db.execute('INSERT INTO pilot_labels VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(label_id,file['project_id'],id,page,category_id,*box,label,crop_path,now()))
            audit(db,file['project_id'],'pilot.label',label_id,after={'file_id':id,'page':page,'category_id':category_id,'label':label,'box':dict(x=box[0],y=box[1],width=box[2],height=box[3])})
        return jsonify(id=label_id,label=label),201

    @app.get('/api/v1/projects/<id>/pilot')
    def pilot_status(id):
        with connect(dbpath) as db:
            project_row(db,id)
            rows=[dict(r) for r in db.execute(f'''SELECT c.id,c.discipline,c.name,
              sum(p.label='positive') positives,sum(p.label='negative') negatives,count(*) total,count(DISTINCT p.file_id) files
              FROM pilot_labels p JOIN catalog c ON c.id=p.category_id WHERE p.project_id=? AND p.file_id IN (SELECT id FROM files WHERE removed=0)
              AND c.id IN ({scope.categories})
              GROUP BY c.id ORDER BY c.discipline,c.name''',(id,))]
        return jsonify(target_per_item=50,items=rows,total=sum(row['total'] for row in rows))

    @app.get('/api/v1/projects/<id>/pilot/export.zip')
    def export_pilot(id):
        with connect(dbpath) as db:
            project_row(db,id);rows=[dict(r) for r in db.execute(f'''SELECT p.*,c.discipline,c.name AS category_name,f.name AS file_name
              FROM pilot_labels p JOIN catalog c ON c.id=p.category_id JOIN files f ON f.id=p.file_id
              WHERE p.project_id=? AND f.removed=0 AND c.id IN ({scope.categories}) ORDER BY p.created''',(id,))]
            audit(db,id,'pilot.export',id,after={'examples':len(rows)})
        stream=io.BytesIO()
        with zipfile.ZipFile(stream,'w',zipfile.ZIP_DEFLATED) as archive:
            archive.writestr('manifest.json',json.dumps({'schema':'bauen-pilot-v1','examples':rows,'instructions':'Positivos são equipamentos reais. Negativos são símbolos/legendas que não devem ser reconhecidos.'},ensure_ascii=False,indent=2))
            for row in rows:
                path=root/row['crop_path']
                if path.is_file(): archive.write(path,f"images/{row['category_id']}/{row['label']}/{row['id']}.png")
        stream.seek(0)
        return send_file(stream,as_attachment=True,download_name='BAUEN-piloto-ia.zip',mimetype='application/zip')

    def counted(db,project):
        return [dict(r) for r in db.execute(f'''SELECT c.id,c.discipline,c.name,c.color,
          sum(m.status='confirmed') confirmed,sum(m.status='pending') pending,sum(m.status='rejected') rejected
          FROM marks m JOIN files f ON f.id=m.file_id LEFT JOIN catalog c ON c.id=m.category_id
          WHERE f.project_id=? AND f.removed=0 AND {scope.marks('m.category_id')}
          GROUP BY c.id ORDER BY c.discipline,c.name''',(project,))]

    @app.get('/api/v1/projects/<id>/summary')
    def summary(id):
        with connect(dbpath) as db:
            project_row(db,id)
            return jsonify(counted(db,id))

    @app.get('/api/v1/projects/<id>/quantities')
    def quantities(id):
        """Quantitativo da tela: contagens em uso e quanto há guardado de outras disciplinas."""
        with connect(dbpath) as db:
            project_row(db,id)
            return jsonify(items=counted(db,id),out_of_scope=scope.hidden(db,id))

    @app.get('/api/v1/projects/<id>/audit')
    def history(id):
        with connect(dbpath) as db:
            project_row(db,id)
            return jsonify([dict(r) for r in db.execute('SELECT * FROM audit WHERE project_id=? ORDER BY id DESC LIMIT 500',(id,))])

    @app.get('/api/v1/projects/<id>/export.<format>')
    def export(id,format):
        if format not in ('xlsx','json'):raise Problem('Formato inválido.',404)
        with connect(dbpath) as db:
            project=project_row(db,id);content=payload(db,project,scope)
            history=[dict(r) for r in db.execute('SELECT * FROM audit WHERE project_id=? ORDER BY id',(id,))]
            audit(db,id,'project.export',id,after={'format':format,'confirmed':sum(i['quantity'] for i in content['items'])})
        if format=='json':
            response=jsonify(content);response.headers['Content-Disposition']='attachment; filename="BAUEN-quantitativos-v1.json"';return response
        return send_file(workbook(content,history),as_attachment=True,download_name='BAUEN-quantitativos.xlsx',mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    register_management(app,root,Problem,data,text,file_row,project_row,parsed_file)
    register_cad(app,root,Problem,data,file_row)
    from .reading_agents import register as register_reading_agents
    register_reading_agents(app,Problem,data,file_row,nomenclature_rules)
    register_symbol_text(app,root,Problem,data,file_row,nomenclature_rules)
    register_quality(app,Problem,data,project_row)
    return app
