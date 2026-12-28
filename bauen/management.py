"""Project/file lifecycle, exclusion masks and local data management endpoints."""
import hashlib
import hmac
import json
from pathlib import Path
import re
import secrets
import sqlite3
import zipfile

from flask import jsonify, request, send_file
from .db import connect, audit, uid, now
from . import disciplines, floors, pavimento_tipo, project_package, settings, storage, zones

# Plantas de uma importação de várias de uma vez: a tela não manda mais que isso.
MANY_FILES = 100


def register(app,root,Problem,data,text,file_row,project_row,parsed_file):
    dbpath=app.config['DB_PATH'];scope=app.config['SCOPE'];secret=secrets.token_bytes(32)
    def signed(value):return hmac.new(secret,json.dumps(value,sort_keys=True).encode(),hashlib.sha256).hexdigest()
    def verify(body,expected):
        if not isinstance(body.get('preview_token'),str) or not hmac.compare_digest(body['preview_token'],expected):
            raise Problem('A prévia mudou. Confira os dados e gere outra prévia.',409)
    def version(body,row):
        if type(body.get('version'))!=int or body['version']!=row['version']:
            raise Problem('Dados alterados em outra aba. Reabra e tente novamente.',409)

    @app.get('/api/v1/files/<id>')
    def file_info(id):
        with connect(dbpath) as db:return jsonify(parsed_file(file_row(db,id)))

    @app.patch('/api/v1/projects/<id>')
    def project_manage(id):
        body=data()
        if set(body)-{'version','name','archived','confirm_name'} or not ({'name','archived'}&set(body)):
            raise Problem('Informe nome ou estado de arquivamento.')
        with connect(dbpath) as db:
            db.execute('BEGIN IMMEDIATE');row=project_row(db,id,allow_archived=True);version(body,row)
            name=text(body['name'],'Nome') if 'name' in body else row['name']
            archived=body.get('archived',bool(row['archived']))
            if type(archived)!=bool:raise Problem('Estado de arquivamento inválido.')
            if archived and not row['archived'] and body.get('confirm_name')!=row['name']:
                raise Problem('Confirme o nome do projeto para arquivar.')
            db.execute('UPDATE projects SET name=?,archived=?,version=version+1 WHERE id=?',(name,int(archived),id))
            result=dict(db.execute('SELECT * FROM projects WHERE id=?',(id,)).fetchone())
            audit(db,id,'project.manage',id,dict(row),result)
        return jsonify(settings.public(result))

    @app.patch('/api/v1/files/<id>')
    def file_manage(id):
        body=data()
        if set(body)-{'version','name','removed','confirm_name','pavimento','depois_de','disciplina'} or not ({'name','removed','pavimento','disciplina'}&set(body)):
            raise Problem('Informe nome, pavimento, disciplina ou remoção da planta.')
        with connect(dbpath) as db:
            db.execute('BEGIN IMMEDIATE');row=file_row(db,id,allow_removed=True);version(body,row)
            name=text(body['name'],'Nome') if 'name' in body else row['name']
            removed=body.get('removed',bool(row['removed']))
            if type(removed)!=bool:raise Problem('Estado da planta inválido.')
            if removed and not row['removed'] and body.get('confirm_name')!=row['name']:
                raise Problem('Confirme o nome da planta para remover.')
            db.execute('UPDATE files SET name=?,removed=?,version=version+1 WHERE id=?',(name,int(removed),id))
            if 'pavimento' in body:
                if not all(isinstance(body.get(key,''),str) for key in ('pavimento','depois_de')):raise Problem('Pavimento inválido.')
                try:floor=floors.assign(db,row,body['pavimento'],body.get('depois_de'))
                except ValueError as exc:raise Problem(str(exc)) from exc
                audit(db,row['project_id'],'file.floor',id,{'name':name,'pavimento':row['pavimento']},{'name':name,'pavimento':floor})
            if 'disciplina' in body:
                if not isinstance(body['disciplina'],str):raise Problem('Disciplina inválida.')
                try:discipline=disciplines.valid(body['disciplina'])
                except ValueError as exc:raise Problem(str(exc)) from exc
                db.execute('UPDATE files SET disciplina=? WHERE id=?',(discipline,id))
                audit(db,row['project_id'],'file.discipline',id,{'name':name,'disciplina':row['disciplina']},{'name':name,'disciplina':discipline})
            result=db.execute('SELECT * FROM files WHERE id=?',(id,)).fetchone()
            if {'name','removed'}&set(body):audit(db,row['project_id'],'file.manage',id,parsed_file(row),parsed_file(result))
        return jsonify(parsed_file(result))

    @app.get('/api/v1/projects/<id>/floors')
    def list_floors(id):
        """Pavimentos e disciplinas para escolher e, com ?file=, os sugeridos pelo nome do arquivo. Com vários
        ?file= (a importação de várias plantas), ``files`` traz os de cada um, e a lista, todos os sugeridos."""
        with connect(dbpath) as db:
            project_row(db,id);names=request.args.getlist('file')[:MANY_FILES]
            found=[{'name':name,'suggestion':floors.suggest(name),'discipline':disciplines.suggest(name,scope.disciplines) if name else ''} for name in names]
            first=found[0] if found else {'suggestion':'','discipline':''}
            return jsonify(options=floors.options(db,id,*(f['suggestion'] for f in found)),in_use=list(floors.in_use(db,id)),suggestion=first['suggestion'],
                           disciplines=disciplines.options(db,id,scope.disciplines),discipline=first['discipline'],**({'files':found} if len(found)>1 else {}))

    @app.patch('/api/v1/projects/<id>/floors')
    def repeat_floor(id):
        """Quantas vezes um pavimento se repete no prédio e, no tipo, de qual a qual pavimento ele vale.
        O total do projeto multiplica as quantidades dele. Com `nome`, o pavimento muda de nome antes, com
        todas as plantas; a troca toda vale ou nada vale."""
        body=data()
        if not {'pavimento','repeticoes'}<=set(body)<={'pavimento','repeticoes','intervalo','nome'}:raise Problem('Informe o pavimento e quantas vezes ele se repete.')
        with connect(dbpath) as db:
            db.execute('BEGIN IMMEDIATE');project_row(db,id);floor=body['pavimento']
            try:
                if 'nome' in body:
                    old,floor=floors.rename(db,id,floor,body['nome'])
                    if floor!=old:audit(db,id,'floor.rename',id,{'pavimento':old},{'pavimento':floor})
                name,before,after=floors.repeat(db,id,floor,body['repeticoes'],body.get('intervalo',floors.KEEP))
            except ValueError as exc:raise Problem(str(exc)) from exc
            if before!=after:audit(db,id,'floor.repeat',id,{'pavimento':name,**before},{'pavimento':name,**after})
        return jsonify(pavimento=name,**after)

    @app.get('/api/v1/files/<id>/pavimento-tipo')
    def floor_type(id):
        """O pavimento tipo escrito no título e no carimbo da planta, lido agora: vale a leitura mais nova,
        também nas plantas importadas antes dela ou com uma leitura que não achou nada."""
        with connect(dbpath) as db:row=file_row(db,id)
        return jsonify(pavimento_tipo=pavimento_tipo.read(row))

    @app.get('/api/v1/files/<id>/zones')
    def list_zones(id):
        with connect(dbpath) as db:file_row(db,id);return jsonify(zones.load(db,id))

    def zone_preview(db,id,body):
        file=file_row(db,id);page=body.get('page');pages=json.loads(file['metadata']).get('pages',[])
        if type(page)!=int or not 0<=page<len(pages):raise Problem('Página inválida.')
        try:box=zones.valid_box(body.get('box'))
        except ValueError as exc:raise Problem(str(exc)) from exc
        name=text(body.get('name'),'Nome da área',80);previous=None
        if body.get('zone_id') is not None and not isinstance(body['zone_id'],str):raise Problem('Área inválida.')
        if body.get('zone_id'):
            previous=db.execute('SELECT * FROM exclusion_zones WHERE id=? AND file_id=?',(body['zone_id'],id)).fetchone()
            if not previous:raise Problem('Área não encontrada.',404)
            version(body,previous)
        marks=[dict(m) for m in db.execute(f"SELECT * FROM marks WHERE file_id=? AND page=? AND status!='rejected' AND {scope.marks()} ORDER BY id",(id,page))
               if zones.contains(box,m['x'],m['y'])]
        token=signed({'file':id,'file_version':file['version'],'box':box,'page':page,'name':name,
                      'previous':dict(previous) if previous else None,'marks':[(m['id'],m['version']) for m in marks]})
        return file,page,box,name,previous,marks,token

    @app.post('/api/v1/files/<id>/zones/preview')
    def preview_zone(id):
        with connect(dbpath) as db:
            *_,marks,token=zone_preview(db,id,data())
        return jsonify(preview_token=token,affected=len(marks),
                       confirmed=sum(m['status']=='confirmed' for m in marks),manual=sum(m['source']=='manual' for m in marks))

    def apply_zone(id,zone_id=None):
        body=data()
        if zone_id:body['zone_id']=zone_id
        elif body.get('zone_id'):raise Problem('Use a rota de edição da área.')
        with connect(dbpath) as db:
            db.execute('BEGIN IMMEDIATE')
            file,page,box,name,previous,marks,token=zone_preview(db,id,body);verify(body,token)
            zid=previous['id'] if previous else uid()
            if previous:
                db.execute('UPDATE exclusion_zones SET page=?,name=?,x=?,y=?,width=?,height=?,version=version+1 WHERE id=?',
                           (page,name,box['x'],box['y'],box['width'],box['height'],zid))
            else:
                db.execute('INSERT INTO exclusion_zones(id,file_id,page,name,x,y,width,height,created) VALUES(?,?,?,?,?,?,?,?,?)',
                           (zid,id,page,name,box['x'],box['y'],box['width'],box['height'],now()))
            for mark in marks:
                attrs=json.loads(mark['attrs']);attrs['exclusion_zone_id']=zid
                db.execute("UPDATE marks SET status='rejected',attrs=?,version=version+1,updated=? WHERE id=?",
                           (json.dumps(attrs,ensure_ascii=False),now(),mark['id']))
                updated=dict(db.execute('SELECT * FROM marks WHERE id=?',(mark['id'],)).fetchone())
                audit(db,file['project_id'],'mark.update',mark['id'],mark,updated)
            current=dict(db.execute('SELECT * FROM exclusion_zones WHERE id=?',(zid,)).fetchone())
            db.execute('UPDATE files SET version=version+1 WHERE id=?',(id,))
            audit(db,file['project_id'],'zone.update' if previous else 'zone.create',zid,
                  dict(previous) if previous else None,dict(current,excluded_marks=len(marks)))
        return jsonify(zone=current,excluded_marks=len(marks)),200 if previous else 201

    app.add_url_rule('/api/v1/files/<id>/zones','create_zone',apply_zone,methods=['POST'])
    app.add_url_rule('/api/v1/files/<id>/zones/<zone_id>','edit_zone',apply_zone,methods=['PATCH'])

    @app.delete('/api/v1/files/<id>/zones/<zone_id>')
    def delete_zone(id,zone_id):
        body=data()
        with connect(dbpath) as db:
            db.execute('BEGIN IMMEDIATE');file=file_row(db,id)
            row=db.execute('SELECT * FROM exclusion_zones WHERE id=? AND file_id=?',(zone_id,id)).fetchone()
            if not row:raise Problem('Área não encontrada.',404)
            version(body,row)
            db.execute('DELETE FROM exclusion_zones WHERE id=?',(zone_id,))
            db.execute('UPDATE files SET version=version+1 WHERE id=?',(id,))
            audit(db,file['project_id'],'zone.delete',zone_id,dict(row),{'marks_restored':0})
        return jsonify(deleted=True,marks_restored=0)

    @app.get('/api/v1/data-status')
    def data_status():
        backups=sorted((root/'backups').glob('BAUEN-backup-*.zip'),reverse=True)
        return jsonify(path=str(root),empty=storage.is_empty(root),
                       backups=[{'name':p.name,'size':p.stat().st_size} for p in backups[:20]],
                       auto_backups=[{'name':p.name,'size':p.stat().st_size} for p in storage.auto_backups(root)])

    @app.post('/api/v1/backups')
    def backup():
        with connect(dbpath) as db:
            audit(db,'system','data.backup','system',after={'application_version':app.config['VERSION']})
        result=storage.create_backup(root)
        return jsonify(**result,download_url='/api/v1/backups/'+result['name']),201

    @app.get('/api/v1/backups/<name>')
    def download_backup(name):
        if not re.fullmatch(r'BAUEN-backup-[0-9TZ]+-[0-9a-f]{8}\.zip',name) or not (root/'backups'/name).is_file():
            raise Problem('Backup não encontrado.',404)
        return send_file(root/'backups'/name,as_attachment=True,download_name=name,mimetype='application/zip')

    @app.post('/api/v1/data/import-preview')
    def data_import_preview():
        body=data()
        if not storage.is_empty(root):raise Problem('A base atual já tem projetos. Use uma pasta de dados nova para restaurar.',409)
        try:
            with storage.staged_import(text(body.get('source'),'Caminho da base',2000)) as (_,details):
                return jsonify(**details,preview_token=signed(details))
        except (ValueError,OSError,KeyError,TypeError,sqlite3.DatabaseError,zipfile.BadZipFile) as exc:raise Problem(str(exc)) from exc

    @app.post('/api/v1/data/import')
    def data_import_apply():
        body=data()
        if not storage.is_empty(root):raise Problem('A base atual já tem projetos. Nenhum dado foi substituído.',409)
        try:
            with storage.staged_import(text(body.get('source'),'Caminho da base',2000)) as (stage,details):
                verify(body,signed(details));storage.install_stage(stage,root)
            with connect(dbpath) as db:audit(db,'system','data.import','system',after=details)
        except (ValueError,OSError,KeyError,TypeError,sqlite3.DatabaseError,zipfile.BadZipFile) as exc:raise Problem(str(exc)) from exc
        return jsonify(imported=details)

    # ---- Projeto em arquivo .qto, para compartilhar com um colega; com ?como=bak, o backup .bak ----
    @app.get('/api/v1/projects/<id>/export')
    def project_export(id):
        with connect(dbpath) as db:row=project_row(db,id,allow_archived=True)
        folder=root/'cache'/'qto';folder.mkdir(parents=True,exist_ok=True)
        for old in [*folder.glob('*.qto'),*folder.glob('*.bak')]:
            try:old.unlink()                    # Só o último: os anteriores já foram baixados.
            except OSError:pass                 # Ainda sendo baixado (Windows trava o arquivo): fica para a próxima.
        bak=request.args.get('como')=='bak'
        name=project_package.nome_do_arquivo(row['name'],'.bak' if bak else '.qto',hora=bak)
        try:project_package.exportar(dbpath,root,id,folder/name)
        except (ValueError,OSError,sqlite3.DatabaseError) as exc:raise Problem(str(exc)) from exc
        return send_file(folder/name,as_attachment=True,download_name=name,mimetype='application/zip')

    def qto_source(body):
        return text(body.get('source'),'Caminho do arquivo .qto',2000).strip().strip('"')

    @app.post('/api/v1/projects/import-preview')
    def project_import_preview():
        source=qto_source(data())
        try:
            with project_package.abrir(source) as (_,manifest):details=project_package.detalhes(dbpath,manifest)
        except (ValueError,OSError,KeyError,TypeError,sqlite3.DatabaseError) as exc:raise Problem(str(exc)) from exc
        return jsonify(**details,preview_token=signed(dict(details,source=source)))

    @app.post('/api/v1/projects/import')
    def project_import():
        body=data();source=qto_source(body);mode=body.get('modo',project_package.NOVO)
        if mode not in (project_package.NOVO,project_package.SUBSTITUIR,project_package.COPIA):raise Problem('Escolha substituir ou criar uma cópia.')
        try:
            with project_package.abrir(source) as (_,manifest):details=project_package.detalhes(dbpath,manifest)
            verify(body,signed(dict(details,source=source)))
            backup=storage.create_backup(root)['name'] if mode==project_package.SUBSTITUIR and details['existe'] else None
            result=project_package.importar(dbpath,root,source,mode)
        except (ValueError,OSError,KeyError,TypeError,sqlite3.DatabaseError) as exc:raise Problem(str(exc)) from exc
        return jsonify(**result,backup=backup)

