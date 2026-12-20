"""Rotas do levantamento automático: iniciar, acompanhar, cancelar, continuar e desfazer."""
import json

from flask import jsonify, request

from .. import floors
from ..db import audit, connect, now
from . import agent, legenda_ia, stages, store
from .runner import Executor, opcoes_do_projeto

ANTERIORES = 12
MAX_DECISOES = 200


def register(app, banco, motor, Problem, data, project_row, original, regras):
    dbpath = app.config['DB_PATH']
    executor = app.extensions['levantamento'] = Executor(app, banco, motor, original, regras)

    def linha(db, id):
        r = db.execute('SELECT * FROM survey_runs WHERE id=?', (id,)).fetchone()
        if not r:
            raise Problem('Levantamento não encontrado.', 404)
        project_row(db, r['project_id'])
        return r

    def publico(db, r, completo=True):
        """Um levantamento como a tela recebe. Em execução, o andamento vem da memória."""
        saida = dict(id=r['id'], projeto=r['project_id'], estado=r['status'], escopo=json.loads(r['scope_json']), opcoes=json.loads(r['options_json']),
                     criado=r['created'], terminado=r['finished'])
        vivo = executor.estado(r['id']) if r['status'] in store.ATIVOS else None
        resumo = json.loads(r['summary_json']) if r['summary_json'] else None
        if completo:
            saida.update(andamento=vivo or json.loads(r['state_json']), resumo=resumo, revisadas=store.revisadas(db, r['id']) if resumo else 0)
        else:
            saida.update(total=resumo['total'] if resumo else None, rotulo=json.loads(r['state_json']).get('rotulo'))
        return saida

    def escopo_valido(db, projeto, escopo):
        """O escopo pedido, só com os campos do tipo dele."""
        if not isinstance(escopo, dict) or escopo.get('tipo') not in ('planta', 'pavimento', 'projeto'):
            raise Problem('Escolha a planta, um pavimento ou o projeto inteiro.')
        if escopo['tipo'] == 'projeto':
            escopo = {'tipo': 'projeto'}
        elif escopo['tipo'] == 'pavimento':
            if not isinstance(escopo.get('pavimento'), str):
                raise Problem('Escolha um pavimento da lista.')
            escopo = {'tipo': 'pavimento', 'pavimento': escopo['pavimento']}
        else:
            if not isinstance(escopo.get('arquivo'), str) or type(escopo.get('pagina')) != int:
                raise Problem('Abra uma planta antes de levantar só ela.')
            escopo = {'tipo': 'planta', 'arquivo': escopo['arquivo'], 'pagina': escopo['pagina']}
        dentro = [(a, n) for a, n, d in store.paginas(db, projeto, escopo) if d]
        if not dentro:
            raise Problem('Não há planta pronta neste escopo. Importe uma planta ou escolha outro pavimento.')
        if escopo['tipo'] == 'planta':         # Guarda o nome: o histórico continua legível se a planta sair do projeto.
            escopo['nome'] = dentro[0][0]['name']
        return escopo

    def ativo(db, projeto):
        return db.execute("SELECT * FROM survey_runs WHERE project_id=? AND status IN ('queued','running') ORDER BY created LIMIT 1", (projeto,)).fetchone()

    def livre(db, projeto):
        if ativo(db, projeto):
            raise Problem('Já há um levantamento em andamento neste projeto. Acompanhe ou cancele antes de começar outro.', 409)

    @app.get('/api/v1/projects/<id>/surveys')
    def list_surveys(id):
        """Levantamento em andamento, os últimos e o que dá para escolher na tela."""
        with connect(dbpath) as db:
            project_row(db, id)
            paginas = store.paginas(db, id, {'tipo': 'projeto'})
            andares = {}
            for arquivo, *_ in paginas:
                andares[arquivo['pavimento']] = andares.get(arquivo['pavimento'], 0)+1
            vivo = ativo(db, id)
            return jsonify(ativo=publico(db, vivo) if vivo else None,
                           anteriores=[publico(db, r, False) for r in db.execute(
                               'SELECT * FROM survey_runs WHERE project_id=? ORDER BY created DESC LIMIT ?', (id, ANTERIORES))],
                           paginas=len(paginas), pavimentos=[{'pavimento': k, 'nome': k or floors.NONE, 'paginas': n} for k, n in andares.items()],
                           etapas=stages.opcoes(), agente=agent.situacao())

    @app.get('/api/v1/projects/<id>/review-queue')
    def review_queue(id):
        """Onde estão as ocorrências que o levantamento deixou para uma pessoa decidir."""
        with connect(dbpath) as db:
            project_row(db, id)
            return jsonify(store.fila(db, id, app.config['SCOPE']))

    @app.get('/api/v1/projects/<id>/legend-links')
    def legend_links(id):
        """Linhas da legenda que o usuário já decidiu: ligadas a um equipamento ou para não usar."""
        with connect(dbpath) as db:
            project_row(db, id)
            return jsonify(store.legenda_publica(db, id, app.config['SCOPE']))

    @app.post('/api/v1/projects/<id>/legend-links')
    def decide_legend(id):
        """Aprova, troca ou recusa as propostas do Leitor de legenda. Vale para os próximos levantamentos."""
        itens = data().get('itens')
        if not isinstance(itens, list) or not 0 < len(itens) <= MAX_DECISOES:
            raise Problem('Envie as linhas da legenda que você decidiu.')
        with connect(dbpath) as db:
            db.execute('BEGIN IMMEDIATE')
            project_row(db, id)
            limpos, criados = [], []
            for item in itens:
                texto = item.get('texto') if isinstance(item, dict) else None
                if not isinstance(texto, str) or not texto.strip() or len(texto) > legenda_ia.MAX_TEXTO:
                    raise Problem('Linha da legenda inválida.')
                equipamento, novo = item.get('equipamento'), item.get('novo')
                if novo is not None:
                    # Equipamento que não estava no catálogo: entra com o nome do dispositivo, sem a instalação.
                    nome = legenda_ia.dispositivo(novo) if isinstance(novo, str) else ''
                    if not nome:
                        raise Problem('Escreva o nome do equipamento novo, por exemplo: Detector multicritério.')
                    equipamento = store.equipamento_novo(db, id, app.config['SCOPE'].disciplines[0], nome)
                    criados.append(dict(id=equipamento, nome=db.execute('SELECT name FROM catalog WHERE id=?', (equipamento,)).fetchone()[0]))
                elif equipamento not in (None, 'esquecer') and not app.config['SCOPE'].category(db, equipamento):
                    raise Problem('Equipamento fora do catálogo.')
                sugestao = item.get('sugestao')
                if sugestao is not None and not (isinstance(sugestao, dict) and isinstance(sugestao.get('equipamento'), str) and len(sugestao['equipamento']) <= 60
                                                 and type(sugestao.get('confianca')) in (int, float) and 0 <= sugestao['confianca'] <= 1):
                    raise Problem('Sugestão da IA inválida.')
                limpos.append(dict(texto=texto, equipamento=equipamento, sugestao=sugestao and {k: sugestao[k] for k in ('equipamento', 'confianca')}))
            mudou = store.decidir_legenda(db, id, limpos, legenda_ia.chave)
            return jsonify(mudou=mudou, criados=criados, linhas=store.legenda_publica(db, id, app.config["SCOPE"]))

    @app.post('/api/v1/projects/<id>/surveys')
    def start_survey(id):
        body = data()
        with connect(dbpath) as db:
            projeto = project_row(db, id)
            escopo = escopo_valido(db, id, body.get('escopo'))
            livre(db, id)
            run = executor.iniciar(db, id, escopo, opcoes_do_projeto(projeto))
            return jsonify(publico(db, linha(db, run))), 202

    @app.get('/api/v1/surveys/<id>')
    def survey(id):
        with connect(dbpath) as db:
            return jsonify(publico(db, linha(db, id)))

    @app.delete('/api/v1/surveys/<id>')
    def cancel_survey(id):
        with connect(dbpath) as db:
            r = linha(db, id)
            if not executor.cancelar(id):
                raise Problem('Este levantamento já terminou.', 409)
            return jsonify(publico(db, r))

    @app.post('/api/v1/surveys/<id>/resume')
    def resume_survey(id):
        """Continua um levantamento que parou no meio, com as mesmas opções."""
        with connect(dbpath) as db:
            r = linha(db, id)
            if r['status'] not in ('interrupted', 'failed', 'cancelled'):
                raise Problem('Só dá para continuar um levantamento que não terminou.', 409)
            livre(db, r['project_id'])
            escopo = escopo_valido(db, r['project_id'], json.loads(r['scope_json']))
            executor.iniciar(db, r['project_id'], escopo, json.loads(r['options_json']), id)
            return jsonify(publico(db, linha(db, id))), 202

    @app.post('/api/v1/surveys/<id>/undo')
    def undo_survey(id):
        """Desfaz a execução inteira. Com ``manter_revisadas``, o que mudou depois dela fica."""
        manter = data().get('manter_revisadas', True)
        if type(manter) != bool:
            raise Problem('Opção inválida.')
        with connect(dbpath) as db:
            db.execute('BEGIN IMMEDIATE')
            r = linha(db, id)
            if r['status'] != 'completed':
                raise Problem('Só dá para desfazer um levantamento concluído, uma vez.', 409)
            livre(db, r['project_id'])
            feito = store.desfazer(db, id, r['project_id'], manter)
            db.execute("UPDATE survey_runs SET status='undone',finished=? WHERE id=?", (now(), id))
            audit(db, r['project_id'], 'survey.undo', id, after=feito, reason='Desfeito pelo usuário'+(', com as revisadas mantidas.' if manter and feito['mantidas'] else '.'), run=id)
            return jsonify(feito)

    @app.get('/api/v1/surveys/<id>/events')
    def survey_events(id):
        """Eventos do Histórico de uma execução, marcação por marcação, em páginas de 200.

        ``before``: só o que veio antes deste evento. Partindo do evento que desfez a execução, para no que a gravou.
        """
        antes = request.args.get('before', type=int)
        with connect(dbpath) as db:
            r = linha(db, id)
            return jsonify([dict(e) for e in db.execute(
                """SELECT * FROM audit WHERE project_id=? AND run_id=? AND action NOT LIKE 'survey.%' AND id<?
                   AND id>coalesce((SELECT max(id) FROM audit WHERE run_id=? AND action='survey.confirm' AND id<?),0) ORDER BY id DESC LIMIT 200""",
                (r['project_id'], id, antes or 2**62, id, antes or 0))])
