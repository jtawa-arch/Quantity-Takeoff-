"""Configurações de cada projeto: sensibilidade da busca e limiar de confiança."""
import json
import math

from flask import jsonify

from .db import connect, audit

DEFAULTS = {'sensitivity': .86, 'threshold': .90}


def _share(low, high, label):
    def check(value):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not low <= value <= high:
            raise ValueError(f'{label} deve ficar entre {low:.0%} e {high:.0%}.')
        return round(float(value), 4)
    return check


CHECKS = {'sensitivity': _share(.65, .99, 'Sensibilidade'), 'threshold': _share(.65, 1., 'Limiar de confiança')}


def load(row):
    """Valores do projeto; o que ainda não foi ajustado usa o padrão."""
    saved = json.loads(row['settings'] or '{}')
    return {key: saved.get(key, value) for key, value in DEFAULTS.items()}


def public(row):
    """Projeto como a tela recebe, com as configurações já lidas."""
    return dict(row, settings=load(row))


def register(app, Problem, data, project_row):
    dbpath = app.config['DB_PATH']

    @app.get('/api/v1/projects/<id>/settings')
    def project_settings(id):
        with connect(dbpath) as db:
            return jsonify(load(project_row(db, id)))

    @app.patch('/api/v1/projects/<id>/settings')
    def change_settings(id):
        body = data()
        if not body or set(body)-set(CHECKS):
            raise Problem('Configuração desconhecida.')
        try:
            values = {key: CHECKS[key](value) for key, value in body.items()}
        except ValueError as exc:
            raise Problem(str(exc)) from exc
        with connect(dbpath) as db:
            db.execute('BEGIN IMMEDIATE')
            row = project_row(db, id)
            before = load(row)
            after = dict(before, **values)
            if after != before:
                db.execute('UPDATE projects SET settings=? WHERE id=?', (json.dumps(dict(json.loads(row['settings'] or '{}'), **values)), id))
                audit(db, id, 'project.settings', id, before, after)
        return jsonify(after)
