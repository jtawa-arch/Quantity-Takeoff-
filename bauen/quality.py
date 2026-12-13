"""Frozen human-declared references and reproducible motor evaluations."""
import hashlib
import io
import json

from flask import jsonify, send_file
from openpyxl import Workbook
from . import __version__
from .db import connect, uid, now, audit
from .evaluation import make_ground_truth, validate_ground_truth, evaluate
from .exports import payload, safe
from .storage import digest
from .tasks import progress

MAX_SNAPSHOT = 20 * 1024 * 1024


def canonical(value):
    text = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)
    if len(text.encode('utf8')) > MAX_SNAPSHOT:
        raise ValueError('Snapshot de avaliação limitado a 20 MB. Use um projeto de teste com menos pranchas.')
    return text


def sha(text):
    return hashlib.sha256(text.encode('utf8')).hexdigest()


def register(app, Problem, data, project_row):
    dbpath = app.config['DB_PATH']
    scope = app.config['SCOPE']

    def title(value, label='Nome'):
        if not isinstance(value, str) or not value.strip() or len(value) > 120:
            raise Problem(label + ': preencha até 120 caracteres.')
        return value.strip()

    def dataset(db, id):
        row = db.execute('SELECT * FROM quality_ground_truth WHERE id=?', (id,)).fetchone()
        if not row:
            raise Problem('Gabarito não encontrado.', 404)
        if sha(row['truth_json']) != row['sha256']:
            raise Problem('O gabarito guardado falhou na verificação de integridade.', 409)
        return row, json.loads(row['truth_json'])

    def store_reference(db, project, name, truth, action):
        validate_ground_truth(truth)
        text = canonical(truth)
        signature = sha(text)
        if db.execute('SELECT id FROM quality_ground_truth WHERE sha256=?', (signature,)).fetchone():
            raise Problem('Este gabarito já está guardado. Selecione-o na lista de avaliações.', 409)
        id, created = uid(), now()
        db.execute('INSERT INTO quality_ground_truth VALUES(?,?,?,?,?,?)',
                   (id, project, name, created, signature, text))
        audit(db, project, action, id, after={'name': name, 'sha256': signature,
              'reviewed_by': truth['reviewed_by'], 'scopes': len(truth['scopes'])})
        return dict(id=id, name=name, sha256=signature, created=created)

    @app.get('/api/v1/projects/<id>/quality')
    def quality(id):
        with connect(dbpath) as db:
            project_row(db, id)
            files = [dict(id=r['id'], name=r['name'], sha256=r['sha256'],
                         pages=[dict(index=i, name=p.get('name', f'Página {i+1}'))
                                for i, p in enumerate(json.loads(r['metadata'])['pages'])])
                     for r in db.execute("SELECT * FROM files WHERE project_id=? AND removed=0 AND kind='pdf' AND status='ready'", (id,))]
            available = {f['sha256'].lower() for f in files}
            # References and runs of disciplines out of use stay stored, off the list.
            in_use = scope.ids(db)
            refs = [];reviewed_pages=set()
            for row in db.execute('''SELECT q.*,p.name project_name FROM quality_ground_truth q
                                    JOIN projects p ON p.id=q.project_id ORDER BY q.created DESC'''):
                truth = json.loads(row['truth_json'])
                if not in_use.issuperset(s['category_id'] for s in truth['scopes']):
                    continue
                pages = {(s['file_sha256'].lower(), s['page']) for s in truth['scopes']}
                reviewed_pages.update(pages)
                refs.append(dict(id=row['id'], name=row['name'], project_name=row['project_name'],
                    created=row['created'], sha256=row['sha256'], reviewer=truth['reviewed_by'],
                    scopes=len(truth['scopes']), pages=len(pages), points=sum(len(s['points']) for s in truth['scopes']),
                    compatible=all(s['file_sha256'].lower() in available for s in truth['scopes']),
                    independent_project=truth.get('source_project_id') != id,
                    reviewed_automatic_labels=truth.get('reviewed_automatic_labels', False)))
            runs = []
            for row in db.execute('SELECT * FROM quality_runs WHERE project_id=? ORDER BY created DESC', (id,)):
                result = json.loads(row['result_json'])
                if not in_use.issuperset(s['category_id'] for s in result['scopes']):
                    continue
                runs.append(dict(id=row['id'], name=row['name'], created=row['created'],
                    ground_truth_id=row['ground_truth_id'], ground_truth_sha256=result['ground_truth_sha256'],
                    application_version=result['prediction_application_version'], stage=result['prediction_stage'],
                    tolerance_pt=result['tolerance_pt'], sources=result['sources'],
                    candidate_metrics=result['candidate_metrics'], scopes=len(result['scopes'])))
            counts = [dict(r) for r in db.execute('''SELECT m.file_id,m.page,m.category_id,
                sum(m.status='confirmed' AND m.source='manual') manual_confirmed,
                sum(m.status='confirmed' AND m.source!='manual') auto_confirmed,
                sum(m.status='pending') pending
                FROM marks m JOIN files f ON f.id=m.file_id
                WHERE f.project_id=? AND f.removed=0 GROUP BY m.file_id,m.page,m.category_id''', (id,))]
        return jsonify(files=files, counts=counts, ground_truths=refs, runs=runs,
            target_pages=3, registered_reference_pages=len(reviewed_pages),
            note='Gabaritos dependem da declaração do revisor. Conferir uma categoria não certifica todos os equipamentos da prancha.')

    @app.post('/api/v1/projects/<id>/quality/ground-truth')
    def freeze(id):
        body = data()
        name = title(body.get('name'))
        reviewer = title(body.get('reviewer'), 'Revisor')
        if body.get('complete') is not True or type(body.get('allow_reviewed_auto', False)) != bool:
            raise Problem('Confirme a conferência completa de cada página/equipamento.')
        scopes = body.get('scopes')
        if not isinstance(scopes, list) or not 1 <= len(scopes) <= 200:
            raise Problem('Selecione de 1 a 200 escopos de página/equipamento.')
        try:
            selected = [(s['file_id'], s['page'], s['category_id']) for s in scopes]
            with connect(dbpath) as db:
                project = project_row(db, id)
                for file, page, category in selected:
                    row = db.execute('SELECT * FROM files WHERE id=? AND project_id=? AND removed=0', (file, id)).fetchone()
                    if not row or digest(row['path']) != row['sha256']:
                        raise Problem('Um original do gabarito está ausente ou alterado.', 409)
                    if not scope.category(db, category):
                        raise Problem('Equipamento do gabarito não encontrado.')
                truth = make_ground_truth(payload(db, project, scope), selected, reviewer,
                    complete=True, allow_reviewed_auto=body.get('allow_reviewed_auto', False))
                result = store_reference(db, id, name, truth, 'quality.reference.freeze')
        except (ValueError, KeyError, TypeError, IndexError, OSError) as exc:
            raise Problem(str(exc)) from exc
        return jsonify(result), 201

    @app.post('/api/v1/projects/<id>/quality/import')
    def import_reference(id):
        body = data()
        name = title(body.get('name'))
        try:
            with connect(dbpath) as db:
                project_row(db, id)
                result = store_reference(db, id, name, body.get('ground_truth'), 'quality.reference.import')
        except (ValueError, KeyError, TypeError, IndexError) as exc:
            raise Problem(str(exc)) from exc
        return jsonify(result), 201

    @app.get('/api/v1/projects/<id>/quality/ground-truth/<reference>.json')
    def download_reference(id, reference):
        with connect(dbpath) as db:
            project_row(db, id)
            row, truth = dataset(db, reference)
        return send_file(io.BytesIO(row['truth_json'].encode('utf8')), as_attachment=True,
                         download_name=f'BAUEN-gabarito-{reference}.json', mimetype='application/json')

    @app.post('/api/v1/projects/<id>/quality/evaluate')
    def score(id):
        body = data()
        name = title(body.get('name'))
        sources = body.get('sources', ['pdf-auto', 'pdf-text'])
        stage = body.get('prediction_stage')
        if not isinstance(sources, list) or not sources or not all(isinstance(s,str) for s in sources) or set(sources)-{'pdf-auto', 'pdf-text'} or len(set(sources)) != len(sources):
            raise Problem('Escolha símbolos por amostra e/ou símbolo + texto.')
        if stage not in ('raw', 'reviewed') or body.get('independent') is not True:
            raise Problem('Informe a etapa das previsões e declare sua independência do gabarito.')
        try:
            with connect(dbpath) as db:
                project = project_row(db, id)
                reference, truth = dataset(db, body.get('ground_truth_id'))
                if truth.get('source_project_id') == id:
                    raise Problem('Crie um projeto separado de teste com os mesmos PDFs. O projeto de referência não deve avaliar a si próprio.', 409)
                if not scope.ids(db).issuperset(s['category_id'] for s in truth['scopes']):
                    raise Problem('Este gabarito inclui equipamentos de uma disciplina fora de uso.', 409)
                predictions = payload(db, project, scope)
                keys = {(s['file_sha256'].lower(), s['page'], s['category_id']) for s in truth['scopes']}
                selected = [m for m in predictions['occurrences'] if m['source'] in sources and
                            (m['sha256'].lower(), m['page'], m['category_id']) in keys]
                gold_ids = {p['id'] for s in truth['scopes'] for p in s['points']}
                if any(m['id'] in gold_ids for m in selected):
                    raise Problem('As previsões reutilizam posições do gabarito. Execute o motor em um projeto independente.', 409)
                changed = sum(m['version'] > 1 or m['status'] == 'rejected' for m in selected)
                if stage == 'raw' and changed:
                    raise Problem('Há previsões alteradas ou descartadas. Classifique esta avaliação como resultado revisado ou use uma busca nova, antes das correções.', 409)
                paths = [(r['path'], r['sha256']) for r in db.execute('SELECT * FROM files WHERE project_id=? AND removed=0', (id,))
                         if r['sha256'].lower() in {k[0] for k in keys}]
            with app.extensions['analysis_compute'](10, 'Comparando previsões com o gabarito…', sources=paths):
                result = evaluate(truth, predictions, body.get('tolerance_pt', 6), tuple(sources))
                progress(80, 'Calculando acertos, falsos positivos e omissões…')
                snapshot = canonical(predictions)
                result.update(name=name, created=now(), ground_truth_id=reference['id'],
                    ground_truth_sha256=reference['sha256'], prediction_sha256=sha(snapshot),
                    prediction_stage=stage, independent_declared=True,
                    reviewed_automatic_labels=truth.get('reviewed_automatic_labels', False),
                    reference_pages=len({(s['file_sha256'],s['page']) for s in truth['scopes']}),
                    warnings=['Métricas de resultado já revisado; não representam o motor bruto.'] if stage=='reviewed' else [],
                    scope_note='Avaliação limitada às páginas e categorias completas do gabarito; não certifica o acervo inteiro.')
            run_id = uid()
            with connect(dbpath) as db:
                project_row(db, id)
                db.execute('INSERT INTO quality_runs VALUES(?,?,?,?,?,?,?,?)',
                    (run_id,id,reference['id'],name,result['created'],sha(snapshot),snapshot,canonical(result)))
                audit(db,id,'quality.evaluate',run_id,after={'ground_truth_sha256':reference['sha256'],
                    'prediction_sha256':sha(snapshot),'stage':stage,'metrics':result['candidate_metrics']})
        except (ValueError, KeyError, TypeError, IndexError, OSError) as exc:
            raise Problem(str(exc)) from exc
        return jsonify(id=run_id, **result), 201

    @app.get('/api/v1/projects/<id>/quality/runs/<run_id>.<format>')
    def download_run(id, run_id, format):
        with connect(dbpath) as db:
            project_row(db, id)
            row = db.execute('SELECT * FROM quality_runs WHERE id=? AND project_id=?', (run_id,id)).fetchone()
            if not row:
                raise Problem('Avaliação não encontrada.',404)
            reference, truth = dataset(db,row['ground_truth_id'])
        result = json.loads(row['result_json'])
        if sha(row['prediction_json']) != row['prediction_sha256'] or result['prediction_sha256'] != row['prediction_sha256']:
            raise Problem('Snapshot da avaliação falhou na verificação de integridade.',409)
        if format == 'json':
            document = dict(evaluation=result,ground_truth=truth,predictions=json.loads(row['prediction_json']))
            return send_file(io.BytesIO(json.dumps(document,ensure_ascii=False,allow_nan=False).encode('utf8')),as_attachment=True,
                download_name=f'BAUEN-avaliacao-{run_id}.json',mimetype='application/json')
        if format != 'xlsx':
            raise Problem('Escolha relatório JSON ou Excel.',404)
        wb = Workbook();summary = wb.active;summary.title='Precisão do motor'
        summary.append(['Indicador','Valor'])
        for key in ('name','created','prediction_application_version','prediction_stage','reviewed_by',
                    'ground_truth_sha256','prediction_sha256','tolerance_pt','scope_note'):
            summary.append([key,safe(result.get(key))])
        for key,value in result['candidate_metrics'].items():summary.append([key,value])
        scopes = wb.create_sheet('Por página e equipamento')
        scopes.append(['SHA-256','Página','Equipamento','Acertos','Falsos positivos','Omissões','Precisão','Recall','F1'])
        for r in result['scopes']:
            scopes.append([safe(v) for v in [r['file_sha256'],r['page']+1,r['category_id'],r['tp'],r['fp'],r['fn'],r['precision'],r['recall'],r['f1']]])
        exceptions = wb.create_sheet('Erros para inspeção')
        exceptions.append(['Tipo','SHA-256','Página','Equipamento','ID'])
        for r in result['scopes']:
            for kind,key in [('Falso positivo','false_positive_ids'),('Omissão','missed_truth_ids')]:
                for position in r[key]:exceptions.append([safe(v) for v in [kind,r['file_sha256'],r['page']+1,r['category_id'],position]])
        for sheet in wb:
            sheet.freeze_panes='A2';sheet.auto_filter.ref=sheet.dimensions
        stream=io.BytesIO();wb.save(stream);stream.seek(0)
        return send_file(stream,as_attachment=True,download_name=f'BAUEN-avaliacao-{run_id}.xlsx',
                         mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
