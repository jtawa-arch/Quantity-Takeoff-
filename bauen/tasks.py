"""Bounded local jobs. Computation yields the data gate; writes remain atomic."""
from contextlib import contextmanager
from functools import wraps
import hashlib
import json
import re
import secrets
import threading
import time

from flask import g, jsonify, request, has_request_context
from .db import connect
from .storage import digest


class Cancelled(Exception):
    pass


def progress(value, label):
    if has_request_context():
        callback = getattr(g, 'task_progress', None)
        if callback:
            callback(value, label)


def partial(points):
    """Achados até aqui (x, y e semelhança): a tela mostra enquanto a busca continua."""
    if has_request_context():
        callback = getattr(g, 'task_partial', None)
        if callback:
            callback([[round(p['x'], 5), round(p['y'], 5), round(p['score'], 3)] for p in points])


@contextmanager
def portion(start, end, prefix=''):
    """Dentro do bloco, o progresso de 0 a 100 ocupa só o trecho de start a end da barra."""
    callback = getattr(g, 'task_progress', None) if has_request_context() else None
    if callback is None:
        yield
        return
    g.task_progress = lambda value, label: callback(start+(end-start)*value/100, prefix+label)
    try:
        yield
    finally:
        g.task_progress = callback


def register(app, gate, Problem, data):
    jobs = {}
    lock = threading.Lock()
    condition = threading.Condition(lock)
    worker_started = False

    @app.errorhandler(Cancelled)
    def cancelled(error):
        return jsonify(error='Análise cancelada antes da gravação.', cancelled=True), 409

    def revision():
        # Ignore export/save audit events. Every actual entity and revision is
        # covered, including rules, exclusions, classifications and removals.
        with connect(app.config['DB_PATH']) as db:
            tables = ('projects', 'files', 'marks', 'exclusion_zones',
                      'symbol_templates', 'nomenclature_rules', 'catalog',
                      'quality_ground_truth', 'quality_runs')
            known = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            rows = [(t, [tuple(r) for r in db.execute(f'SELECT * FROM {t} ORDER BY rowid')])
                    for t in tables if t in known]
        return hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()

    @contextmanager
    def compute(value=10, label='Analisando a planta…', sources=(), strict=True):
        """Libera o banco durante o cálculo. ``strict``: qualquer edição feita no meio descarta o
        resultado. Sem ele, quem chamou concilia os achados com o levantamento atual ao gravar.
        """
        progress(value, label)
        before = revision() if strict else None
        originals = [(path, expected) for path, expected in sources]
        try:
            if any(digest(path) != expected for path, expected in originals):
                raise Problem('Um PDF original foi alterado. Reimporte antes de analisar.', 409)
        except OSError as exc:
            raise Problem('Um PDF original não está disponível.', 409) from exc
        held = g.pop('data_gate_held', False)
        if held:
            gate.release()
        try:
            yield
        finally:
            if held:
                gate.acquire()
                g.data_gate_held = True
        if strict and revision() != before:
            raise Problem('O levantamento mudou durante a análise. Gere uma nova busca; suas alterações foram preservadas.', 409)
        try:
            if any(digest(path) != expected for path, expected in originals):
                raise Problem('Um PDF original mudou durante a análise. Nenhum resultado foi gravado.', 409)
        except OSError as exc:
            raise Problem('Um PDF original deixou de estar disponível. Nenhum resultado foi gravado.', 409) from exc
        progress(94, 'Conferindo resultados antes de gravar…')

    app.extensions['analysis_compute'] = compute

    def public(job, after=None):
        # Os achados parciais só viajam quando mudaram desde a última consulta.
        hidden = {'body', 'path', 'cancel'} | ({'partial'} if after is None or job['partial_version'] <= after else set())
        return {k: v for k, v in job.items() if k not in hidden}

    def update(job, percent, label):
        with lock:
            if job['cancel']:
                raise Cancelled()
            job['progress'] = max(job['progress'], min(99, int(percent)))
            job['stage'] = label

    def found(job, points):
        with lock:
            if job['cancel']:
                raise Cancelled()
            job.update(partial=points, partial_version=job['partial_version']+1)

    def work():
        while True:
            with condition:
                condition.wait_for(lambda: any(j['status'] == 'queued' for j in jobs.values()))
                job = next(j for j in jobs.values() if j['status'] == 'queued')
                job.update(status='running', stage='Preparando análise…', progress=2)
            try:
                with app.test_request_context(job['path'], method='POST', json=job['body'],
                                              headers={'X-Bauen-Client': '1'}):
                    g.task_progress = lambda p, s: update(job, p, s)
                    g.task_partial = lambda points: found(job, points)
                    # The normal guards, validators, error handling and teardown
                    # are reused. The callback never escapes the request context.
                    response = app.full_dispatch_request()
                    result = response.get_json()
                    with lock:
                        status = 'cancelled' if result and result.get('cancelled') else 'completed' if response.status_code < 400 else 'failed'
                        job.update(status=status,
                                   progress=100, stage='Cancelado antes da gravação' if status=='cancelled' else 'Concluído' if response.status_code < 400 else 'Falha na análise',
                                   result=result, http_status=response.status_code, finished=time.time())
            except Cancelled:
                with lock:
                    job.update(status='cancelled', stage='Cancelado antes da gravação', finished=time.time())
            except Exception:
                app.logger.exception('Falha na tarefa')
                with lock:
                    job.update(status='failed', stage='Falha na análise', http_status=500,
                               result={'error': 'Não foi possível concluir a análise.'}, finished=time.time())

    @app.post('/api/v1/tasks')
    def create_task():
        nonlocal worker_started
        body = data()
        path, payload = body.get('path'), body.get('body', {})
        if not isinstance(path, str) or not re.fullmatch(
            r'/(files/[a-zA-Z0-9-]+/(auto-count-pdf|validate-nomenclature|symbol-text/preview)|projects/[a-zA-Z0-9-]+/(templates/run|quality/evaluate))', path
        ) or not isinstance(payload, dict):
            raise Problem('Tipo de tarefa inválido.')
        if len(json.dumps(payload)) > 65536:
            raise Problem('Parâmetros de tarefa grandes demais.')
        with condition:
            for key in list(jobs):
                if jobs[key].get('finished', time.time()) < time.time() - 1800:
                    del jobs[key]
            if sum(j['status'] in ('queued', 'running') for j in jobs.values()) >= 4:
                raise Problem('Há quatro análises em andamento. Aguarde uma terminar.', 429)
            # Keep bounded results even in a long-running desktop session.
            done = [k for k, j in jobs.items() if j['status'] not in ('queued', 'running')]
            for key in done[:-15]:
                del jobs[key]
            key = secrets.token_urlsafe(24)
            job = dict(id=key, path='/api/v1' + path, body=payload, status='queued',
                       progress=0, stage='Na fila', created=time.time(), cancel=False,
                       partial=[], partial_version=0)
            jobs[key] = job
            if not worker_started:
                threading.Thread(target=work, name='bauen-analysis', daemon=True).start()
                worker_started = True
            condition.notify()
            result = public(job)
        return jsonify(result), 202

    @app.get('/api/v1/tasks/<key>')
    def get_task(key):
        with lock:
            if key not in jobs:
                raise Problem('Tarefa expirada ou servidor reiniciado. Confira o levantamento antes de repetir.', 404)
            return jsonify(public(jobs[key], request.args.get('after', type=int)))

    @app.delete('/api/v1/tasks/<key>')
    def cancel_task(key):
        with lock:
            job = jobs.get(key)
            if not job:
                raise Problem('Tarefa não encontrada.', 404)
            if job['status'] == 'queued':
                job.update(cancel=True, status='cancelled', stage='Cancelado na fila', finished=time.time())
            elif job['status'] == 'running':
                job['cancel'] = True
                job['stage'] = 'Cancelamento solicitado; aguardando etapa atual…'
            return jsonify(public(job))

    return compute
