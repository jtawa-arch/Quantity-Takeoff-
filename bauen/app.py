import hashlib
import logging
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
from . import __version__, cad_search, floors, pavimento_tipo, project_package, servidor, settings, storage, zones
from . import disciplines as plant_disciplines
from .management import register as register_management
from .cad_review import register as register_cad
from .symbol_text import register as register_symbol_text
from .tasks import register as register_tasks, partial, portion
from .quality import register as register_quality
from PIL import Image
from werkzeug.exceptions import HTTPException
from .survey import aprender, names as survey_names, references as survey_references
from .db import connect, init, outdated, uid, now, audit, passar_equipamento
from .scope import ACTIVE, Scope
from .importers import pdf_import, dxf_import, convert_dwg, converter_status
from .symbol_search import search, search_labelled
from .sheet import open_sheet
from .labels import reading_score
from .match_merge import merge_new_matches
from .text_validation import default_rules, valid_pattern, valid_region, extract_labels, reconcile
from .graphics import render_detail
from .exports import payload, served_floor, workbook
from .reference_corpus import sheets as reference_sheets, sheet_by_id, source_for, preview_for

class Problem(Exception):
    def __init__(self,message,status=400,**extra):self.message=message;self.status=status;self.extra=extra

def create_app(data_dir=None,disciplines=ACTIVE):
    app=Flask(__name__,static_folder='static',static_url_path='/static');scope=Scope(disciplines)
    root=Path(data_dir).expanduser().resolve() if data_dir else storage.default_data_dir().resolve()
    legacy=Path(__file__).resolve().parent.parent/'data'
    # One-time migration only when the destination is empty and a local legacy
    # data folder was deliberately carried alongside this package.
    if not data_dir and not os.environ.get('BAUEN_DATA_DIR') and legacy.resolve()!=root and (legacy/'quantitativos.sqlite3').is_file() and storage.is_empty(root):
        with storage.staged_import(legacy) as (stage,_):storage.install_stage(stage,root)
    root.mkdir(parents=True,exist_ok=True);(root/'files').mkdir(exist_ok=True)
    dbpath=root/'quantitativos.sqlite3';blocks=root/'cache'/'cad'
    try:storage.auto_backup(root)
    except (OSError,sqlite3.Error,ValueError):
        # Sem espaço ou banco com defeito: avisa no console e abre assim mesmo, para o usuário agir.
        logging.getLogger(__name__).exception('Backup automático do banco falhou.')
    if dbpath.exists() and outdated(dbpath):storage.create_backup(root)
    init(dbpath)
    survey_references.usar(dbpath)              # As Referências ficam no banco, fora da página.
    app.config.update(MAX_CONTENT_LENGTH=100*1024*1024,TRUSTED_HOSTS=['localhost','127.0.0.1','[::1]'],
                      DB_PATH=dbpath,DATA_DIR=root,VERSION=__version__,SCOPE=scope)
    data_gate=threading.RLock()

    @app.before_request
    def guard():
        if request.method in ('POST','PUT','PATCH','DELETE') and request.headers.get('X-Bauen-Client')!='1':
            raise Problem('Requisição recusada. Utilize a interface local.',403)
        # A tela de IA espera o servidor pela rede: não segura as outras requisições enquanto isso.
        if request.path.startswith('/api/') and not ('/tasks' in request.path or request.path.startswith('/api/v1/ia') or request.path.endswith(('/detail','/drawing','/health'))):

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
    def problem(e):return jsonify(error=e.message,**e.extra),e.status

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
        if row['removed'] and not allow_removed:raise Problem('Planta removida do levantamento. Restaure em Ferramentas, Gerenciar plantas e projetos.',410)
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
            attrs['symbol_evidence']={'method':candidate.get('method'),
                'score':candidate['score'],'distance_pt':round(near[0][0],2)}
            attrs['score']=candidate['score']
            # Categoria genérica TM vira a categoria específica da simbologia;
            # não promove status pendente a confirmado automaticamente.
            updated_category=category_id if good and row['category_id']=='TEL-RJ45' else row['category_id']
            db.execute('UPDATE marks SET category_id=?,attrs=?,status=?,version=version+1,updated=? WHERE id=?',
                       (updated_category,json.dumps(attrs,ensure_ascii=False),
                        'pending' if not good else row['status'],now(),row['id']))
            linked+=1
        return remaining,linked

    def original(file):
        path=root/'files'/file['id']/'original.pdf'
        return path if path.is_file() else Path(file['path'])

    def save_found(db,file,page,category_id,matches,box,**details):
        """Concilia os achados com o levantamento atual e grava só os novos, sempre como pendentes.

        Várias amostras do mesmo equipamento se complementam: nada do que já foi marcado,
        confirmado ou excluído é apagado ou volta.
        """
        size=json.loads(file['metadata'])['pages'][page];id=file['id']
        inside=len(matches);matches=zones.outside(zones.load(db,id,page),matches,page)
        same=[dict(r) for r in db.execute("SELECT x,y,status,source FROM marks WHERE file_id=? AND page=? AND category_id=? AND source!='pdf-text'",(id,page,category_id))]
        old=[m for m in same if m['source']=='pdf-auto']
        accepted,suppressed=merge_new_matches(matches,old,[m for m in same if m['source']!='pdf-auto'],size['width'],size['height'],box)
        accepted,linked=link_symbol_to_existing_text(db,id,page,accepted,category_id,size['width'],size['height'])
        run=uid()[:12];records=[]
        for number,match in enumerate(accepted):
            attrs={k:v for k,v in match.items() if k not in ('x','y','label')}|details
            if match.get('label'):attrs['nomenclature_validation']=match['label']
            records.append({'page':page,'x':match['x'],'y':match['y'],'category_id':category_id,'source':'pdf-auto',
                            'source_key':f'pdf-auto:{page}:{category_id}:{run}:{number}','attrs':attrs})
        save_marks(db,id,records)
        return dict(new=len(records),linked=linked,suppressed=suppressed,excluded_zones=inside-len(matches),
                    retained=len(old),rejected=sum(m['status']=='rejected' for m in old))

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
        return render_template('index.html',version=__version__,disciplines=scope.disciplines,sheets=len(reference_sheets()))

    @app.get('/api/v1/health')
    def health():return jsonify(version=__version__,mode='local-single-user',dwg=converter_status())

    @app.get('/api/v1/projects')
    def projects():
        with connect(dbpath) as db:return jsonify([settings.public(r) for r in db.execute('SELECT * FROM projects '+('' if request.args.get('include_archived')=='1' else 'WHERE archived=0 ')+'ORDER BY created DESC')])

    @app.post('/api/v1/projects')
    def create_project():
        name=text(data().get('name'),'Nome');id=uid()
        with connect(dbpath) as db:
            db.execute('INSERT INTO projects(id,name,created) VALUES(?,?,?)',(id,name,now()));audit(db,id,'project.create',id,after={'name':name})
        return jsonify(id=id,name=name,archived=0,version=1,settings=dict(settings.DEFAULTS)),201

    @app.get('/api/v1/catalog')
    def catalog():
        with connect(dbpath) as db:return jsonify([dict(r) for r in db.execute(f'SELECT * FROM catalog WHERE id IN ({scope.categories}) ORDER BY discipline,name')])

    def chosen_symbol(db,symbol):
        """Planta, página e retângulo do símbolo escolhido para um equipamento novo, conferidos."""
        if not isinstance(symbol,dict):raise Problem('Símbolo inválido.')
        file=file_row(db,str(symbol.get('file_id','')));pages=json.loads(file['metadata']).get('pages',[]);page=symbol.get('page')
        if file['kind']!='pdf' or file['status']!='ready':raise Problem('Escolha o símbolo em uma planta em PDF.')
        if type(page)!=int or not 0<=page<len(pages):raise Problem('Página inválida.')
        try:box={k:float(symbol[k]) for k in ('x','y','width','height')}
        except (KeyError,TypeError,ValueError) as exc:raise Problem('Retângulo do símbolo inválido.') from exc
        if not all(math.isfinite(v) for v in box.values()) or not (box['x']>=0 and box['y']>=0 and box['width']>0 and box['height']>0
                and box['x']+box['width']<=1.000001 and box['y']+box['height']<=1.000001):
            raise Problem('O símbolo precisa estar dentro da página.')
        return file,page,box

    @app.post('/api/v1/catalog')
    def add_category():
        """Equipamento novo. Com ``symbol``, o desenho escolhido na planta já vira amostra do projeto dela."""
        b=data();name=survey_names.padrao(text(b.get('name'),'Equipamento'));disc=b.get('discipline',scope.disciplines[0]);color=b.get('color','#2563eb')
        if disc not in scope.disciplines:raise Problem('Disciplina fora de uso. Use: '+', '.join(scope.disciplines)+'.')
        if not isinstance(color,str) or not re.fullmatch(r'#[0-9a-fA-F]{6}',color):raise Problem('Cor inválida.')
        def same_name(db):
            names=[r['name'] for r in db.execute('SELECT name FROM catalog WHERE discipline=?',(disc,))]
            same=next((other for other in names if floors.plain(other)==floors.plain(name)),None)
            if same:raise Problem(f'O equipamento "{same}" já está no catálogo.',409)
            # Acionador PNE e Acionador de emergência PNE: as mesmas palavras, uma dentro da outra.
            like=None if b.get('parecido_ok') is True else survey_names.parecido(name,names)
            if like:raise Problem(f'Já existe "{like}", com nome parecido. Se for o mesmo equipamento, use esse; se for outro, marque "É outro equipamento".',409,parecido=like)
        symbol=None
        if b.get('symbol') is not None:
            with connect(dbpath) as db:
                same_name(db);file,page,box=chosen_symbol(db,b['symbol'])
                known=[(original(dict(id=t['file_id'],path=t['path'])),t['sha256'],t['page'],{k:t[k] for k in ('x','y','width','height')},t['category_id'])
                       for t in db.execute("SELECT t.*,f.path,f.sha256 FROM symbol_templates t JOIN files f ON f.id=t.file_id WHERE t.project_id=? AND f.kind='pdf' AND f.removed=0",(file['project_id'],))]
            # Planta desenhada: o desenho precisa ser procurável e não pode ser o de outro equipamento.
            if json.loads(file['metadata'])['pages'][page].get('content_mode')=='vetorial':
                try:found=aprender.conferir(open_sheet(original(file),page,file['sha256']),box,None,known)
                except (OSError,ValueError,RuntimeError) as exc:raise Problem(f'Não deu para ler o símbolo: {exc}') from exc
                if found.get('outro'):
                    with connect(dbpath) as db:other=db.execute('SELECT name FROM catalog WHERE id=?',(found['outro'],)).fetchone()
                    raise Problem(f"Este símbolo já é de {other['name'] if other else 'outro equipamento'}. Escolha esse equipamento na lista ou outro símbolo.",409)
                if 'caixa' not in found:raise Problem(found['motivo'].replace('neste ponto','escolhido'))
            symbol=(file,page,box)
        id='CUSTOM-'+uid()[:12]
        with connect(dbpath) as db:
            db.execute('BEGIN IMMEDIATE')
            same_name(db)
            db.execute('INSERT INTO catalog VALUES(?,?,?,?)',(id,disc,name,color))
            if symbol:
                file,page,box=symbol;file=file_row(db,file['id']);template=uid()
                db.execute("INSERT INTO symbol_templates(id,project_id,file_id,page,category_id,x,y,width,height,created,origin) VALUES(?,?,?,?,?,?,?,?,?,?,'amostra')",
                           (template,file['project_id'],file['id'],page,id,box['x'],box['y'],box['width'],box['height'],now()))
                audit(db,file['project_id'],'catalog.create',id,after={'name':name,'discipline':disc,'color':color,'template':template,'file_id':file['id'],'page':page,**box})
        return jsonify(id=id,amostra=bool(symbol)),201

    @app.post('/api/v1/catalog/<id>/merge')
    def merge_category(id):
        """Equipamento cadastrado em dobro: pontos, desenhos e decisões dele passam para ``into``, e ele sai do catálogo.

        Só um equipamento cadastrado pelo usuário pode sair; os do catálogo do programa voltariam na próxima abertura.
        O ponto que já tinha um igual do outro equipamento no mesmo lugar sai da contagem, para não contar duas vezes."""
        into=data().get('into')
        with connect(dbpath) as db:
            db.execute('BEGIN IMMEDIATE')
            old,new=scope.category(db,id),scope.category(db,into) if isinstance(into,str) else None
            if not old:raise Problem('Equipamento não encontrado.',404)
            if not id.startswith('CUSTOM-'):raise Problem('Só um equipamento cadastrado por você pode sair do catálogo. Escolha-o como o repetido.')
            if not new or into==id:raise Problem('Escolha o equipamento que fica.')
            if db.execute("SELECT 1 FROM survey_runs WHERE status IN ('queued','running')").fetchone():
                raise Problem('Espere o levantamento em andamento terminar para juntar equipamentos.',409)
            old_name,new_name=old['name'],new['name']
            repeated=0
            for m in db.execute("SELECT m.*,f.project_id FROM marks m JOIN files f ON f.id=m.file_id WHERE m.category_id=? AND m.status!='rejected'",(id,)).fetchall():
                if db.execute("SELECT 1 FROM marks WHERE file_id=? AND page=? AND category_id=? AND status!='rejected' AND abs(x-?)<0.002 AND abs(y-?)<0.002",
                              (m['file_id'],m['page'],into,m['x'],m['y'])).fetchone():
                    note=f'Repetido ao juntar {old_name} em {new_name}.'
                    db.execute("UPDATE marks SET status='rejected',note=?,version=version+1,updated=? WHERE id=?",(note,now(),m['id']))
                    audit(db,m['project_id'],'mark.update',m['id'],{'status':m['status']},{'status':'rejected','note':note},reason=note)
                    repeated+=1
            projects=passar_equipamento(db,id,into)
            for project in sorted(projects):
                audit(db,project,'catalog.merge',id,{'equipamento':id,'nome':old_name},{'equipamento':into,'nome':new_name,'repetidos':repeated},
                      reason=f'"{old_name}" era o mesmo equipamento que "{new_name}" e foi juntado nele.')
        return jsonify(nome_antigo=old_name,nome=new_name,repetidos=repeated)

    @app.get('/api/v1/files/<id>/symbol')
    def symbol_under(id):
        """Símbolo em volta de um clique, para escolher o desenho de um equipamento: {caixa} ou {caixa: null}."""
        try:page=int(request.args['page']);x=float(request.args['x']);y=float(request.args['y'])
        except (KeyError,TypeError,ValueError) as exc:raise Problem('Ponto inválido.') from exc
        with connect(dbpath) as db:file=file_row(db,id)
        if not 0<=page<len(json.loads(file['metadata']).get('pages',[])) or not (0<=x<=1 and 0<=y<=1):raise Problem('Ponto inválido.')
        return jsonify(caixa=symbol_at(file,page,x,y))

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
                                    'positions':1,'points_rj45':entry['points_rj45'],
                                    'engine':'text-v1','method':'text','score':reading_score(entry['confidence'],False)},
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
        """Plantas na ordem dos pavimentos, cada uma com as vezes e o intervalo do pavimento dela."""
        with connect(dbpath) as db:
            project_row(db,id);repeated,spans=floors.repeats(db,id),floors.spans(db,id)
            rows=[parsed_file(r) for r in db.execute('SELECT * FROM files f WHERE project_id=? '+('' if request.args.get('include_removed')=='1' else 'AND removed=0 ')+'ORDER BY '+floors.ORDER,(id,))]
        for row in rows:row['pavimento_repeticoes'],row['pavimento_intervalo']=repeated.get(row['pavimento'],1) if row['pavimento'] else 1,floors.interval(spans.get(row['pavimento']))
        return jsonify(rows)

    @app.get('/api/v1/reference-sheets')
    def bundled_reference_sheets():
        """Pranchas entregues como referência, sem gabaritos certificados."""
        return jsonify(reference_sheets())

    @app.get('/api/v1/reference-sheets/<sheet_id>/preview')
    def bundled_sheet_preview(sheet_id):
        sheet=sheet_by_id(sheet_id)
        if not sheet:raise Problem('Planta de referência não encontrada.',404)
        preview=preview_for(sheet)
        if not preview.is_file():raise Problem('Prévia indisponível.',404)
        return send_file(preview,mimetype='image/jpeg')

    @app.post('/api/v1/projects/<project>/reference-sheets/<sheet_id>/import')
    @serialized
    def import_reference_sheet(project,sheet_id):
        """Importação voluntária; a cópia não cria nem confirma marcações."""
        sheet=sheet_by_id(sheet_id)
        if not sheet:raise Problem('Planta de referência não encontrada.',404)
        source=source_for(sheet)
        if not source.is_file():raise Problem('Arquivo do acervo indisponível.',404)
        digest=hashlib.sha256(source.read_bytes()).hexdigest()
        if digest!=sheet['sha256']:
            raise Problem('Acervo alterado: a soma SHA-256 não coincide com o manifesto.',409)
        with connect(dbpath) as db:
            project_row(db,project)
            existing=db.execute('SELECT id FROM files WHERE project_id=? AND sha256=?',(project,digest)).fetchone()
            if existing:raise Problem('Esta planta já está neste projeto. Se foi removida, restaure em Ferramentas, Gerenciar plantas e projetos.',409)
        id=uid();folder=root/'files'/id;folder.mkdir()
        copy=folder/'original.pdf'
        try:
            shutil.copy2(source,copy)
            meta,marks=pdf_import(copy,folder)
            meta['reference_origin']={
                'sheet_id':sheet['id'],'project':sheet['project'],
                'revision':sheet['revision'],'sha256':digest,
                'validated_quantities':False,'training_labels':False,
                'warning':'Planta de referência: valide legenda, equipamentos e ocorrências antes de quantificar.'}
            with connect(dbpath) as db:
                db.execute('INSERT INTO files(id,project_id,name,kind,sha256,path,converted_path,status,metadata,created) VALUES(?,?,?,?,?,?,?,?,?,?)',
                    (id,project,sheet['filename'],'pdf',digest,str(copy),None,'ready',json.dumps(meta,ensure_ascii=False),now()))
                floors.assign(db,{'id':id,'project_id':project},floors.suggest(sheet['filename']))
                db.execute('UPDATE files SET disciplina=? WHERE id=?',(plant_disciplines.suggest(sheet["filename"],disciplines),id))
                save_marks(db,id,marks)
                audit(db,project,'reference_sheet.import',id,after={'sheet_id':sheet['id'],'sha256':digest,'candidates':len(marks)})
            return jsonify(id=id,status='ready',candidates=len(marks),source='biblioteca_pranchas'),201
        except Exception as exc:
            shutil.rmtree(folder,ignore_errors=True)
            if isinstance(exc,Problem):raise
            if isinstance(exc,sqlite3.IntegrityError):raise Problem('Arquivo já importado.',409) from exc
            raise Problem(f'Não foi possível importar a planta: {str(exc)[:200]}') from exc

    def opened(digest,read):
        """O que se faz com o DXF já aberto: o índice da busca por bloco e o pavimento tipo escrito no título."""
        def use(doc):
            cad_search.keep(doc,digest,blocks);read.append(pavimento_tipo.safe(pavimento_tipo.from_dxf,doc))
        return use

    @app.post('/api/v1/projects/<project>/files')
    @serialized
    def upload(project):
        upload=request.files.get('file')
        if not upload or not upload.filename:raise Problem('Selecione PDF, DWG ou DXF.')
        name=upload.filename.replace('\\','/').split('/')[-1][:200];kind=Path(name).suffix.lower().lstrip('.')
        if kind not in ('pdf','dwg','dxf'):raise Problem('Formato permitido: PDF, DWG ou DXF.')
        # Sem o campo, vale o pavimento escrito no código do arquivo.
        floor=request.form.get('pavimento',floors.suggest(name));after=request.form.get('depois_de')
        try:discipline=plant_disciplines.valid(request.form.get('disciplina',plant_disciplines.suggest(name,disciplines)))
        except ValueError as exc:raise Problem(str(exc)) from exc
        with connect(dbpath) as db:
            project_row(db,project)
            try:floors.place(db,project,floor,after)
            except ValueError as exc:raise Problem(str(exc)) from exc
        id=uid();folder=root/'files'/id;folder.mkdir();source=folder/f'original.{kind}';upload.save(source)
        digest=hashlib.sha256(source.read_bytes()).hexdigest()
        try:
            with connect(dbpath) as db:
                existing=db.execute('SELECT id FROM files WHERE project_id=? AND sha256=?',(project,digest)).fetchone()
                if existing:raise Problem('Este arquivo já está no projeto. Use a que já existe ou restaure em Ferramentas, Gerenciar plantas e projetos.',409)
            converted=None;status='ready';marks=[];read=[]
            if kind=='pdf':meta,marks=pdf_import(source,folder);read.append(pavimento_tipo.safe(pavimento_tipo.from_pdf,source))
            elif kind=='dxf':meta,marks=dxf_import(source,folder,opened(digest,read))
            else:
                if not source.read_bytes()[:6].startswith(b'AC10'):raise Problem('Cabeçalho DWG inválido. Confira o arquivo original.')
                try:
                    converted=folder/'converted.dxf';provenance=convert_dwg(source,converted)
                    provenance['sha256']=hashlib.sha256(converted.read_bytes()).hexdigest()
                    meta,marks=dxf_import(converted,folder,opened(provenance['sha256'],read));meta['conversion']=provenance
                except Exception as e:
                    status='awaiting_conversion';converted=None
                    meta={'pages':[],'layers':[],'warnings':[str(e)],'conversion':{'validated':False}}
            # O pavimento tipo escrito no título fica com a planta; quem importa confirma ou corrige.
            meta['pavimento_tipo']=read[0] if read else None
            with connect(dbpath) as db:
                db.execute('INSERT INTO files(id,project_id,name,kind,sha256,path,converted_path,status,metadata,created) VALUES(?,?,?,?,?,?,?,?,?,?)',(id,project,name,kind,digest,str(source),str(converted) if converted else None,status,json.dumps(meta,ensure_ascii=False),now()))
                floor=floors.assign(db,{'id':id,'project_id':project},floor,after)
                db.execute('UPDATE files SET disciplina=? WHERE id=?',(discipline,id))
                save_marks(db,id,marks);audit(db,project,'file.import',id,after={'name':name,'sha256':digest,'candidates':len(marks),'status':status,'pavimento':floor,'disciplina':discipline})
            return jsonify(id=id,status=status,candidates=len(marks),pavimento_tipo=meta['pavimento_tipo']),201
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
        digest=hashlib.sha256(path.read_bytes()).hexdigest();read=[]
        try:meta,marks=dxf_import(path,folder,opened(digest,read))
        except Exception as e:
            path.unlink(missing_ok=True);raise Problem(f'DXF inválido: {str(e)[:200]}') from e
        meta['pavimento_tipo']=read[0] if read else None
        meta['conversion']={'tool':'Conversão externa informada pelo usuário','validated':True,
          'validation_scope':'Leitura e auditoria DXF; equivalência ao DWG deve ser conferida visualmente.',
          'sha256':digest}
        with connect(dbpath) as db:
            current=file_row(db,id)
            if current['status']!='awaiting_conversion':raise Problem('Conversão já vinculada.',409)
            db.execute('UPDATE files SET status=?,metadata=?,converted_path=?,version=version+1 WHERE id=?',('ready',json.dumps(meta,ensure_ascii=False),str(path),id))
            save_marks(db,id,marks);audit(db,row['project_id'],'dwg.attach_conversion',id,after=meta['conversion'])
        return jsonify(id=id,candidates=len(marks),pavimento_tipo=meta['pavimento_tipo'])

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
        db.execute("INSERT INTO symbol_templates(id,project_id,file_id,page,category_id,x,y,width,height,created) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (uid(),current_file['project_id'],file_id,page,category_id,x,y,w,h,now()))
        return True

    METHOD={'vector':'assinatura vetorial','raster':'comparação de imagem','both':'assinatura vetorial e imagem'}

    def shown(masks,page):
        """Publica os achados parciais, sem os das áreas excluídas."""
        return lambda rows:partial(zones.outside(masks,rows,page))

    @app.post('/api/v1/files/<id>/auto-count-pdf')
    @serialized
    def auto_count_pdf(id):
        """Busca os símbolos iguais à amostra. Todo achado entra como Pendente, com a pontuação."""
        body=data();category_id=body.get('category_id');page=body.get('page');template=body.get('template');region=body.get('region')
        with_text=body.get('with_text',False)
        if type(with_text)!=bool:raise Problem('Opção Símbolo + texto inválida.')
        with connect(dbpath) as db:
            file=file_row(db,id);pages=json.loads(file['metadata']).get('pages',[])
            if file['kind']!='pdf' or file['status']!='ready': raise Problem('A contagem por amostra está disponível para PDF pronto.')
            if type(page)!=int or not 0<=page<len(pages): raise Problem('Página inválida.')
            if not scope.category(db,category_id): raise Problem('Selecione um equipamento válido.')
            min_score=body.get('min_score',settings.load(project_row(db,file['project_id']))['sensitivity'])
            masks=zones.load(db,id,page);rules=nomenclature_rules(db,file['project_id']) if with_text else []
        sheet=(original(file),file['sha256'],page);options=dict(min_score=min_score,region=region,cache=root/'cache'/'busca',publish=shown(masks,page))
        try:
            with compute(6,'Lendo a planta…',sources=[sheet[:2]],strict=False):
                matches=search_labelled(sheet,template,sheet,rules,category_id,**options) if with_text else search(sheet,template,sheet,**options)
        except ValueError as exc: raise Problem(str(exc)) from exc
        report=matches.report
        with connect(dbpath) as db:
            db.execute('BEGIN IMMEDIATE')
            file=file_row(db,id)
            if not scope.category(db,category_id): raise Problem('Selecione um equipamento válido.')
            result=save_found(db,file,page,category_id,matches,template,template=template,min_score=min_score,region=region)
            sample_saved=save_symbol_sample(db,file,id,page,category_id,template) if body.get('save_template') else False
            audit(db,file['project_id'],'auto.pdf',id,after={
                'category_id':category_id,'page':page,'new':result['new'],'pending':result['new'],
                'existing_retained':result['retained'],'suppressed':result['suppressed'],'linked_to_text':result['linked'],
                'min_score':min_score,'region':region,'with_text':with_text,'layer':report['layer'],'seconds':report['seconds']})
        return jsonify(found=result['new'],pending=result['new'],matches=len(matches),existing_retained=result['retained'],
                       suppressed=result['suppressed'],linked_to_text=result['linked'],excluded_preserved=result['rejected'],
                       min_score=min_score,method=METHOD[report['layer']],sample_saved=sample_saved,
                       diagnostics=dict(report,excluded_zones=result['excluded_zones']))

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
            min_score=settings.load(project_row(db,id))['sensitivity'];masks=zones.load(db,target_id,page_number)
        sheet=(original(target),target['sha256'],page_number);show=shown(masks,page_number);computed=[];seen=[];skipped=[]
        with compute(4,'Preparando a biblioteca de símbolos…',sources=[(original(f),f['sha256']) for f in {f['id']:f for f in [target,*origins.values()]}.values()],strict=False):
            for index,model in enumerate(models):
                origin=origins[model['file_id']];box={field:model[field] for field in ('x','y','width','height')}
                with portion(5+88*index/len(models),5+88*(index+1)/len(models),f'Símbolo {index+1} de {len(models)} · '):
                    try:matches=search((original(origin),origin['sha256'],model['page']),box,sheet,min_score,cache=root/'cache'/'busca',publish=lambda rows:show(seen+rows))
                    except ValueError as exc:skipped.append({'template_id':model['id'],'category_id':model['category_id'],'reason':str(exc)});continue
                seen=seen+list(matches);computed.append((model,matches,box))
        per_type=[]
        with connect(dbpath) as db:
            db.execute('BEGIN IMMEDIATE')
            project_row(db,id);target=file_row(db,target_id)
            for model,matches,box in computed:
                if not scope.category(db,model['category_id']):continue
                result=save_found(db,target,page_number,model['category_id'],matches,box,sample_template_id=model['id'],min_score=min_score)
                audit(db,id,'auto.pdf.templates',target_id,after={
                    'model':model['id'],'category_id':model['category_id'],'page':page_number,'new':result['new'],'layer':matches.report['layer'],
                    'discarded_or_previous':result['suppressed'],'linked_to_text':result['linked'],'seconds':matches.report['seconds']})
                per_type.append({'category_id':model['category_id'],'template_id':model['id'],'candidates':len(matches),'new':result['new'],
                                 'vector':matches.report['vector'],'raster':matches.report['raster'],'layer':matches.report['layer']})
        total=sum(row['new'] for row in per_type)
        return jsonify(found=total,pending=total,processed=len(computed),per_type=per_type,skipped=skipped)

    def symbol_at(file,page,x,y):
        """Símbolo em volta do clique numa planta vetorial em PDF: a caixa dele, ou None (ponto livre)."""
        pages=json.loads(file['metadata']).get('pages',[])
        if file['kind']!='pdf' or file['status']!='ready' or pages[page].get('content_mode')!='vetorial':return None
        try:return aprender.perto(open_sheet(original(file),page,file['sha256']),x,y)
        except (OSError,ValueError,RuntimeError):return None

    @app.post('/api/v1/files/<id>/marks')
    def mark(id):
        b=data()
        with connect(dbpath) as db:
            row=file_row(db,id);pages=json.loads(row['metadata']).get('pages',[])
            page=b.get('page');x=b.get('x');y=b.get('y');cat=b.get('category_id')
            if type(page)!=int or not 0<=page<len(pages):raise Problem('Página inválida.')
            if any(type(v) not in (float,int) or not math.isfinite(v) or not 0<=v<=1 for v in [x,y]):raise Problem('Marque um ponto dentro da planta.')
            if not scope.category(db,cat):raise Problem('Selecione um equipamento.')
        # O clique encaixa no símbolo: do lado dele, o ponto vai para o centro, e o mesmo símbolo não conta duas vezes.
        box=symbol_at(row,page,x,y)
        if box:x,y=box['x']+box['width']/2,box['y']+box['height']/2
        with connect(dbpath) as db:
            row=file_row(db,id)
            if not scope.category(db,cat):raise Problem('Selecione um equipamento.')
            if zones.inside(zones.load(db,id,page),x,y):raise Problem('Esta posição está em uma área excluída.',409)
            if box:
                duplicate=db.execute('SELECT id FROM marks WHERE file_id=? AND page=? AND category_id=? AND x BETWEEN ? AND ? AND y BETWEEN ? AND ? AND status!=?',
                                     (id,page,cat,box['x'],box['x']+box['width'],box['y'],box['y']+box['height'],'rejected')).fetchone()
                if duplicate:
                    name=db.execute('SELECT name FROM catalog WHERE id=?',(cat,)).fetchone()
                    raise Problem(f"Este símbolo já tem um ponto de {name['name'] if name else 'este equipamento'}.",409)
            duplicate=db.execute('SELECT id FROM marks WHERE file_id=? AND page=? AND category_id=? AND abs(x-?)<0.001 AND abs(y-?)<0.001 AND status!=?',(id,page,cat,x,y,'rejected')).fetchone()
            if duplicate:raise Problem('Já existe uma marcação deste equipamento neste ponto.',409)
            status=b.get('status','pending')
            if status not in ('pending','confirmed'):raise Problem('Estado inválido para uma nova marcação.')
            key='manual:'+uid();m={'page':page,'x':x,'y':y,'category_id':cat,'source':'manual','source_key':key,'status':status}
            save_marks(db,id,[m]);created=db.execute('SELECT * FROM marks WHERE file_id=? AND source_key=?',(id,key)).fetchone()
            audit(db,row['project_id'],'mark.create',created['id'],after=dict(created))
        return jsonify(dict(created)),201

    def learned_follow(db,row,after):
        """A amostra aprendida muda de equipamento com a marcação à mão que a ensinou.

        Excluir o ponto não apaga o desenho: excluir é sobre a contagem, e o que foi ensinado continua
        valendo. Um desenho ensinado por engano sai em Meus símbolos."""
        if row['source']=='manual' and after['category_id'] and after['category_id']!=row['category_id']:
            db.execute('UPDATE symbol_templates SET category_id=? WHERE mark_id=? AND origin=?',(after['category_id'],row['id'],aprender.ORIGEM))

    @app.post('/api/v1/marks/<id>/amostra')
    def learn_from_mark(id):
        """Marcação à mão vira amostra do equipamento: o próximo levantamento procura os desenhos iguais."""
        def no(motivo,**extra):return jsonify(guardada=False,motivo=motivo,**extra)
        with connect(dbpath) as db:
            row=db.execute(f"SELECT m.*,f.project_id FROM marks m JOIN files f ON f.id=m.file_id WHERE m.id=? AND {scope.marks('m.category_id')}",(id,)).fetchone()
            if not row:raise Problem('Marcação não encontrada.',404)
            file=file_row(db,row['file_id'])
            if row['source']!='manual' or row['status']=='rejected' or not row['category_id']:return no('Só uma marcação à mão ensina um desenho.')
            if file['kind']!='pdf' or file['status']!='ready':return no('Só plantas em PDF ensinam desenhos.')
            if db.execute('SELECT 1 FROM symbol_templates WHERE mark_id=?',(id,)).fetchone():return no('Este ponto já ensinou o desenho dele.')
            if db.execute('SELECT COUNT(*) FROM symbol_templates WHERE project_id=? AND category_id=? AND origin=?',
                          (row['project_id'],row['category_id'],aprender.ORIGEM)).fetchone()[0]>=aprender.POR_EQUIPAMENTO:
                return no('Este equipamento já aprendeu desenhos demais pelas marcações. Confira em Meus símbolos.')
            known=[(original(dict(id=t['file_id'],path=t['path'])),t['sha256'],t['page'],{k:t[k] for k in ('x','y','width','height')},t['category_id'])
                   for t in db.execute("SELECT t.*,f.path,f.sha256 FROM symbol_templates t JOIN files f ON f.id=t.file_id WHERE t.project_id=? AND f.kind='pdf' AND f.removed=0",(row['project_id'],))]
        try:
            found=aprender.amostra(original(file),file['sha256'],row['page'],row['x'],row['y'],row['category_id'],known)
        except (OSError,ValueError,RuntimeError) as exc:
            return no(f'Não deu para ler o desenho: {exc}')
        if 'caixa' not in found:
            if found.get('outro'):
                with connect(dbpath) as db:
                    other=db.execute('SELECT name FROM catalog WHERE id=?',(found['outro'],)).fetchone()
                return no(f"Este desenho já está guardado como {other['name'] if other else 'outro equipamento'}.",outro=found['outro'])
            return no(found['motivo'])
        box=found['caixa']
        with connect(dbpath) as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT * FROM marks WHERE id=?',(id,)).fetchone()
            if not row or row['status']=='rejected' or db.execute('SELECT 1 FROM symbol_templates WHERE mark_id=?',(id,)).fetchone():
                return no('A marcação mudou enquanto o desenho era lido.')
            template=uid()
            db.execute('INSERT INTO symbol_templates(id,project_id,file_id,page,category_id,x,y,width,height,created,origin,mark_id) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
                       (template,file['project_id'],file['id'],row['page'],row['category_id'],box['x'],box['y'],box['width'],box['height'],now(),aprender.ORIGEM,id))
            audit(db,file['project_id'],'symbol_template.learn',template,after={'mark_id':id,'category_id':row['category_id'],'file_id':file['id'],'page':row['page'],**box})
        return jsonify(guardada=True,id=template,caixa=box)

    @app.post('/api/v1/files/<id>/clear-marks')
    def clear_marks(id):
        """Zera a contagem de uma página: saem os pontos do levantamento e os marcados à mão.

        Os desenhos ensinados continuam em Meus símbolos; cada ponto apagado fica no Histórico."""
        page=data().get('page')
        with connect(dbpath) as db:
            db.execute('BEGIN IMMEDIATE')
            file=file_row(db,id);pages=json.loads(file['metadata']).get('pages',[])
            if type(page)!=int or not 0<=page<len(pages):raise Problem('Página inválida.')
            if db.execute("SELECT 1 FROM survey_runs WHERE project_id=? AND status IN ('queued','running')",(file['project_id'],)).fetchone():
                raise Problem('Espere o levantamento em andamento terminar para limpar a planta.',409)
            rows=[dict(r) for r in db.execute(f'SELECT * FROM marks WHERE file_id=? AND page=? AND {scope.marks()}',(id,page))]
            for r in rows:
                db.execute('UPDATE symbol_templates SET mark_id=NULL WHERE mark_id=?',(r['id'],))   # O desenho ensinado fica.
                db.execute('DELETE FROM marks WHERE id=?',(r['id'],))
                audit(db,file['project_id'],'mark.delete',r['id'],before=r,reason='Planta limpa.')
            shown=sum(r['status']!='rejected' for r in rows)
            audit(db,file['project_id'],'plant.clear',id,after={'page':page,'apagadas':shown,'manuais':sum(r['source']=='manual' and r['status']!='rejected' for r in rows),'com_historico':len(rows)},
                  reason=f"Contagem da planta {file['name']}, página {page+1}, zerada.")
        return jsonify(apagadas=shown,total=len(rows))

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
                learned_follow(db,row,after)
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
                learned_follow(db,row,current)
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

    def finish_totals(db,project):
        """O que entra na planilha (confirmados) e o que ainda espera revisão, nas plantas em uso."""
        row=db.execute(f"""SELECT count(DISTINCT f.id) plantas,sum(m.status='confirmed') confirmadas,sum(m.status='pending') pendentes
                           FROM files f LEFT JOIN marks m ON m.file_id=f.id AND {scope.marks('m.category_id')}
                           WHERE f.project_id=? AND f.removed=0""",(project,)).fetchone()
        return {'plantas':row['plantas'],'confirmadas':row['confirmadas'] or 0,'pendentes':row['pendentes'] or 0}

    @app.get('/api/v1/projects/<project>/finalize')
    def finish_preview(project):
        """Antes de Finalizar: os totais e o nome comum da planilha e do backup .bak."""
        with connect(dbpath) as db:
            row=project_row(db,project)
            return jsonify(nome=row['name'],arquivo=project_package.nome_do_arquivo(row['name'],'',hora=True),**finish_totals(db,project))

    @app.post('/api/v1/projects/<project>/finalize')
    def finish_project(project):
        """Levantamento finalizado: fica no Histórico, com os totais do momento."""
        with connect(dbpath) as db:
            project_row(db,project)
            totals=finish_totals(db,project)
            audit(db,project,'project.finalize',project,after=dict(totals,finalized_at=now()))
        return jsonify(**totals)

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
        """Contagens de cada equipamento: no projeto e em cada pavimento, na ordem de exibição.

        O pavimento traz o que as plantas dele têm, uma vez, quantas vezes ele se repete e, no tipo, de qual
        a qual pavimento vale; o total do projeto multiplica cada pavimento pelas suas repetições."""
        repeated=floors.repeats(db,project);spans=floors.spans(db,project);total={}
        levels={r['pavimento']:dict(r,repeticoes=repeated.get(r['pavimento'],1),intervalo=floors.interval(spans.get(r['pavimento'])),items=[]) for r in db.execute(
            f'SELECT f.pavimento,count(*) files FROM files f WHERE f.project_id=? AND f.removed=0 GROUP BY f.pavimento ORDER BY {floors.ORDER}',(project,))}
        for r in db.execute(f'''SELECT f.pavimento,c.id,c.discipline,c.name,c.color,
          sum(m.status='confirmed') confirmed,sum(m.status='pending') pending,sum(m.status='rejected') rejected
          FROM marks m JOIN files f ON f.id=m.file_id LEFT JOIN catalog c ON c.id=m.category_id
          WHERE f.project_id=? AND f.removed=0 AND {scope.marks('m.category_id')}
          GROUP BY f.pavimento,c.id ORDER BY c.discipline,c.name''',(project,)):
            item=dict(r);level=levels[item.pop('pavimento')];level['items'].append(item)
            times={key:item[key]*level['repeticoes'] for key in ('confirmed','pending','rejected')}
            if item['id'] not in total:total[item['id']]=dict(item,**times)
            else:
                for key,value in times.items():total[item['id']][key]+=value
        return list(total.values()),list(levels.values())

    @app.get('/api/v1/projects/<id>/summary')
    def summary(id):
        with connect(dbpath) as db:
            project_row(db,id)
            return jsonify(counted(db,id)[0])

    @app.get('/api/v1/projects/<id>/quantities')
    def quantities(id):
        """Quantitativo da tela: contagens em uso e quanto há guardado de outras disciplinas."""
        with connect(dbpath) as db:
            project_row(db,id);items,levels=counted(db,id)
            return jsonify(items=items,floors=levels,out_of_scope=scope.hidden(db,id))

    @app.get('/api/v1/projects/<id>/audit')
    def history(id):
        with connect(dbpath) as db:
            project_row(db,id)
            # De um levantamento automático, só as etapas; as marcações dele abrem em /surveys/<id>/events.
            return jsonify([dict(r) for r in db.execute("""SELECT * FROM audit WHERE project_id=? AND (run_id IS NULL OR action LIKE 'survey.%')
                                                           ORDER BY id DESC LIMIT 500""",(id,))])

    @app.get('/api/v1/projects/<id>/export.<format>')
    def export(id,format):
        """Projeto inteiro ou, com ?pavimento=, só as plantas de um pavimento. Com &andar= também, um dos
        andares que o pavimento tipo atende (o 8 do tipo do 7º ao 10º), contado uma vez."""
        if format not in ('xlsx','json'):raise Problem('Formato inválido.',404)
        floor,andar=request.args.get('pavimento'),request.args.get('andar')
        if andar is not None and (floor is None or not re.fullmatch('[0-9]{1,3}',andar)):raise Problem('Diga o pavimento tipo e o número do andar.',400)
        with connect(dbpath) as db:
            project=project_row(db,id)
            if andar is not None:
                andar=int(andar)
                if andar not in floors.serves(db,id,floor):raise Problem('Este pavimento não atende esse andar.',404)
            content=payload(db,project,scope,floor,andar)
            if floor is not None and not content['files']:raise Problem('Este pavimento não tem plantas no projeto.',404)
            history=[dict(r) for r in db.execute('SELECT * FROM audit WHERE project_id=? ORDER BY id',(id,))]
            audit(db,id,'project.export',id,after={'format':format,'confirmed':sum(i['quantity'] for i in content['items'])}|({} if floor is None else {'pavimento':floor or floors.NONE})|({} if andar is None else {'andar':andar}))
        name='BAUEN-quantitativos'
        if floor is not None:
            label=floor or floors.NONE if andar is None else served_floor({'pavimento':floor},andar)
            name+='-'+(re.sub('[^a-z0-9]+','-',floors.plain(label).lower()).strip('-') or 'pavimento')
        if format=='json':
            response=jsonify(content);response.headers['Content-Disposition']=f'attachment; filename="{name}-v1.json"';return response
        return send_file(workbook(content,history),as_attachment=True,download_name=name+'.xlsx',mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    register_management(app,root,Problem,data,text,file_row,project_row,parsed_file)
    register_cad(app,root,Problem,data,file_row,project_row,nomenclature_rules)
    settings.register(app,Problem,data,project_row)
    servidor.register(app,Problem,data,dbpath)
    from .reading_agents import register as register_reading_agents
    register_reading_agents(app,Problem,data,file_row,nomenclature_rules)
    register_symbol_text(app,root,Problem,data,file_row,nomenclature_rules)
    register_quality(app,Problem,data,project_row)
    from .survey.routes import register as register_survey
    register_survey(app,data_gate,import_lock,Problem,data,project_row,original,nomenclature_rules)
    return app
