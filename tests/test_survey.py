"""Levantamento automático por regras: as três etapas, a execução em segundo plano e a volta atrás."""
from contextlib import closing
import io
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import time
import unittest
from unittest.mock import patch

from openpyxl import load_workbook

import plantas
from bauen import servidor
from bauen.app import create_app
from bauen.db import init
from bauen.survey import confirmer, contracts, names, validator

H = {'X-Bauen-Client': '1'}
os.environ.setdefault('QTO_COFRE', 'memoria')    # Os testes nunca usam a ativação real deste computador.
PONTOS = [('detector', 150, 150, 'DF-01'), ('detector', 350, 150, 'DF-02'), ('detector', 550, 150, 'DF-03'), ('detector', 750, 150, 'DF-04'),
          ('acionador', 150, 500, 'AM-01'), ('avisador', 180, 500, 'AV-01'), ('central', 300, 700, 'CDI-01')]
TERREO = plantas.planta(PONTOS)
PAVIMENTO = plantas.planta([('detector', 150, 150), ('detector', 350, 150), ('acionador', 600, 600), ('avisador', 630, 600)])


class Caso(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.pasta = Path(self.temp.name)/'data'
        troca = patch.object(servidor, '_cofre', servidor.CofreMemoria())   # Sem ativação: a IA do servidor cai nas regras.
        troca.start()
        self.addCleanup(troca.stop)
        self.abrir()
        self.projeto = self.post('/projects', dict(name='Levantamento')).json['id']

    def abrir(self):
        self.app = create_app(self.pasta)
        self.cliente = self.app.test_client()
        self.executor = self.app.extensions['levantamento']

    def tearDown(self):
        self.temp.cleanup()

    def get(self, caminho):
        return self.cliente.get('/api/v1'+caminho)

    def post(self, caminho, corpo=None):
        return self.cliente.post('/api/v1'+caminho, json=corpo or {}, headers=H)

    def patch(self, caminho, corpo):
        return self.cliente.patch('/api/v1'+caminho, json=corpo, headers=H)

    def delete(self, caminho):
        return self.cliente.delete('/api/v1'+caminho, headers=H)

    def importar(self, nome, conteudo):
        r = self.cliente.post(f'/api/v1/projects/{self.projeto}/files', data={'file': (io.BytesIO(conteudo), nome)}, headers=H)
        self.assertEqual(r.status_code, 201, r.json)
        return r.json['id']

    def iniciar(self, **escopo):
        return self.post(f'/projects/{self.projeto}/surveys', dict(escopo=escopo or dict(tipo='projeto')))

    def esperar(self, id, estados=('completed', 'failed', 'cancelled')):
        fim = time.monotonic()+60
        while time.monotonic() < fim:
            r = self.get(f'/surveys/{id}').json
            if r['estado'] in estados:
                return r
            time.sleep(.02)
        self.fail('O levantamento não terminou.')

    def levantar(self, **escopo):
        r = self.iniciar(**escopo)
        self.assertEqual(r.status_code, 202, r.json)
        r = self.esperar(r.json['id'])
        self.assertEqual(r['estado'], 'completed', r['andamento'])
        return r

    def desfazer(self, r, manter=False):
        return self.post(f"/surveys/{r['id']}/undo", dict(manter_revisadas=manter))

    def marcas(self, arquivo):
        return self.get(f'/files/{arquivo}/marks').json

    def mudar(self, marca, **campos):
        r = self.patch('/marks', dict(changes=[dict(id=marca['id'], version=marca['version'])], updates=campos))
        self.assertEqual(r.status_code, 200, r.json)

    def por_equipamento(self, arquivo, status):
        saida = {}
        for m in self.marcas(arquivo):
            if m['status'] == status and m['category_id']:
                saida[m['category_id']] = saida.get(m['category_id'], 0)+1
        return saida

    def amostras(self):
        return self.get(f'/projects/{self.projeto}/templates').json


class ExecucaoTest(Caso):
    def test_reads_the_legend_counts_and_confirms_above_the_threshold(self):
        terreo, pv1 = self.importar('SDAI-EX-1005-TER-R00.pdf', TERREO), self.importar('SDAI-EX-1006-PV1-R00.pdf', PAVIMENTO)
        r = self.levantar()
        self.assertEqual(self.por_equipamento(terreo, 'confirmed'), {'SDAI-001': 4, 'SDAI-003': 1, 'SDAI-004': 1, 'SDAI-005': 1})
        self.assertEqual(self.por_equipamento(pv1, 'confirmed'), {'SDAI-001': 2, 'SDAI-003': 1, 'SDAI-004': 1})
        self.assertEqual([(p['pavimento'], p['confirmados'], p['revisar'], p['rejeitados'], p['diferenca']) for p in r['resumo']['pavimentos']],
                         [('Térreo', 7, 0, 0, None), ('Pavimento 1', 4, 0, 0, None)])
        self.assertEqual(r['resumo']['plantas'][0]['ignorados'], {'legenda': 4})
        self.assertEqual([(e['estado'], e['itens']) for e in r['andamento']['etapas'].values()], [('feito', 11)]*3)
        marca = next(m for m in self.marcas(terreo) if m['category_id'] == 'SDAI-003')
        parecer = marca['attrs']['survey']
        self.assertEqual((parecer['run'], parecer['metodo'], parecer['fonte'], parecer['acao'], parecer['origem']), (r['id'], 'vetor', 'legenda', 'confirmar', 'regra'))
        self.assertGreaterEqual(marca['attrs']['score'], .95)
        self.assertIn('símbolo da legenda', parecer['motivo'])
        # A legenda virou a biblioteca do projeto.
        self.assertEqual({(a['category_id'], a['origin']) for a in self.amostras()}, {(c, 'legenda') for c in ('SDAI-001', 'SDAI-003', 'SDAI-004', 'SDAI-005')})

    def test_history_says_who_when_and_why(self):
        self.importar('TER.pdf', TERREO)
        r = self.levantar()
        eventos = self.get(f'/projects/{self.projeto}/audit').json
        self.assertEqual([(e['action'], e['author']) for e in eventos if e['run_id']],
                         [('survey.confirm', 'Aprovador (regras)'), ('survey.validate', 'Inspetor (regras)'), ('survey.count', 'Contador (regras)')])
        self.assertEqual({e['author'] for e in eventos if not e['run_id']}, {'Usuário'})
        marcacoes = self.get(f"/surveys/{r['id']}/events").json
        self.assertEqual((len(marcacoes), {e['author'] for e in marcacoes}), (7, {'Aprovador (regras)'}))
        self.assertTrue(all(e['reason'] and e['created'] for e in marcacoes))

    def test_history_lists_the_run_and_its_undo_apart(self):
        self.importar('TER.pdf', TERREO)
        r = self.levantar()
        self.desfazer(r)
        ids = {e['action']: e['id'] for e in self.get(f'/projects/{self.projeto}/audit').json if e['run_id']}
        acoes = lambda evento: [e['action'] for e in self.get(f"/surveys/{r['id']}/events?before={ids[evento]}").json]
        self.assertEqual(acoes('survey.confirm'), ['mark.create']*7)
        self.assertEqual(sorted(acoes('survey.undo')), ['mark.delete']*7+['symbol_template.delete']*4)

    def test_review_queue_says_where_the_pending_ones_are(self):
        # Acionador sem avisador por perto: um no térreo e dois no pavimento 1.
        pv1 = self.importar('SDAI-EX-1006-PV1-R00.pdf', plantas.planta([('acionador', 200, 200), ('acionador', 600, 200), ('avisador', 600, 700)]))
        terreo = self.importar('SDAI-EX-1005-TER-R00.pdf', plantas.planta([('detector', 200, 200), ('acionador', 600, 200)]))
        self.importar('SDAI-EX-1007-COB-R00.pdf', plantas.planta([('detector', 200, 200)]))
        self.levantar()
        fila = lambda: [(q['arquivo'], q['pagina'], q['pavimento'], q['quantidade']) for q in self.get(f'/projects/{self.projeto}/review-queue').json]
        self.assertEqual(fila(), [(terreo, 0, 'Térreo', 1), (pv1, 0, 'Pavimento 1', 2)])
        marca = next(m for m in self.marcas(terreo) if m['status'] == 'pending')
        self.assertEqual((marca['attrs']['survey']['resultado'], marca['attrs']['survey']['confianca']), ('suspeito', .8))
        self.mudar(marca, status='confirmed')
        self.assertEqual(fila(), [(pv1, 0, 'Pavimento 1', 2)])
        # Pendente de qualquer origem entra na fila: um ponto marcado à mão como pendente também.
        self.post(f'/files/{terreo}/marks', dict(page=0, x=.9, y=.9, category_id='SDAI-001', status='pending'))
        self.assertEqual(fila(), [(terreo, 0, 'Térreo', 1), (pv1, 0, 'Pavimento 1', 2)])
        self.assertEqual(self.get('/projects/outro/review-queue').status_code, 404)

    def test_nothing_is_confirmed_below_the_threshold(self):
        arquivo = self.importar('PV1.dxf', plantas.desenho([('DET_FUMACA', 20, 20), ('DETECTOR_DE_FUMACA', 60, 20)], {'DET_FUMACA': 'circulo', 'DETECTOR_DE_FUMACA': 'circulo'}))
        self.levantar()
        estados = {m['block']: m['status'] for m in self.marcas(arquivo)}
        self.assertEqual(estados, {'DET_FUMACA': 'pending', 'DETECTOR_DE_FUMACA': 'confirmed'})
        outro = self.importar('PV2.dxf', plantas.desenho([('DETECTOR_DE_FUMACA', 20, 20)], {'DETECTOR_DE_FUMACA': 'circulo'}))
        self.patch(f'/projects/{self.projeto}/settings', dict(threshold=.95))
        self.levantar(tipo='planta', arquivo=outro, pagina=0)
        marca = self.marcas(outro)[0]
        self.assertEqual((marca['status'], marca['attrs']['survey']['acao']), ('pending', 'revisar'))
        self.assertIn('abaixo do limiar de 95%', marca['attrs']['survey']['motivo'])

    def test_running_again_changes_nothing_and_reports_the_difference(self):
        arquivo = self.importar('TER.pdf', TERREO)
        self.levantar()
        foto = lambda: {m['id']: (m['version'], m['status']) for m in self.marcas(arquivo)}
        antes = foto()
        r = self.levantar()
        self.assertEqual(foto(), antes)
        self.assertEqual((r['resumo']['total']['confirmados'], r['resumo']['plantas'][0]['diferenca'], len(self.amostras())), (7, {}, 4))
        # Uma planta nova no projeto não muda a diferença das outras.
        self.importar('PV1.pdf', PAVIMENTO)
        r = self.levantar()
        self.assertEqual([p['diferenca'] for p in r['resumo']['plantas']], [{}, None])

    def test_excluded_areas_are_not_counted(self):
        arquivo = self.importar('TER.pdf', TERREO)
        area = dict(page=0, name='Reforma', box=dict(x=130/1190, y=130/842, width=40/1190, height=40/842))
        previa = self.post(f'/files/{arquivo}/zones/preview', area).json
        self.assertEqual(self.post(f'/files/{arquivo}/zones', dict(area, preview_token=previa['preview_token'])).status_code, 201)
        planta = self.levantar()['resumo']['plantas'][0]
        self.assertEqual((planta['ignorados'], planta['achados']['SDAI-001']), ({'legenda': 4, 'áreas excluídas': 1}, 3))

    def test_the_users_word_is_final(self):
        arquivo = self.importar('TER.pdf', TERREO)
        manual = self.post(f'/files/{arquivo}/marks', dict(page=0, x=150/1190, y=150/842, category_id='SDAI-001')).json
        self.levantar()
        marcas = self.marcas(arquivo)
        self.assertEqual(sum(m['category_id'] == 'SDAI-001' for m in marcas), 4)          # O manual não foi repetido.
        detectores = [m for m in marcas if m['category_id'] == 'SDAI-001' and m['id'] != manual['id']]
        self.mudar(detectores[0], status='rejected')
        self.mudar(detectores[1], category_id='SDAI-002')
        central = next(m for m in marcas if m['category_id'] == 'SDAI-005')
        self.mudar(central, status='pending')
        r = self.levantar()
        depois = {m['id']: (m['status'], m['category_id']) for m in self.marcas(arquivo)}
        novas = [m for m in self.marcas(arquivo) if m['id'] not in {x['id'] for x in marcas}]
        self.assertEqual([(m['status'], m['attrs']['survey']['regras']) for m in novas], [('rejected', ['sobreposto'])])   # Fica para auditoria, sem contar.
        self.assertEqual(depois[detectores[0]['id']], ('rejected', 'SDAI-001'))
        self.assertEqual(depois[detectores[1]['id']][1], 'SDAI-002')
        self.assertEqual(depois[central['id']], ('pending', 'SDAI-005'))                  # Reaberta pelo usuário: fica aberta.
        self.assertEqual(r['resumo']['total']['mudou'], 0)

    def test_undo_restores_the_whole_run_and_can_keep_what_was_reviewed(self):
        arquivo = self.importar('TER.pdf', TERREO)
        manual = self.post(f'/files/{arquivo}/marks', dict(page=0, x=.5, y=.9, category_id='SDAI-010')).json
        r = self.levantar()
        self.assertEqual(r['revisadas'], 0)
        self.mudar(next(m for m in self.marcas(arquivo) if m['category_id'] == 'SDAI-005'), status='rejected')
        self.assertEqual(self.get(f"/surveys/{r['id']}").json['revisadas'], 1)
        self.assertEqual(self.desfazer(r, manter=True).json, dict(apagadas=6, restauradas=0, mantidas=1, simbolos=4))
        self.assertEqual({m['category_id'] for m in self.marcas(arquivo)}, {'SDAI-005', 'SDAI-010'})
        self.assertEqual((self.desfazer(r).status_code, self.amostras()), (409, []))
        # Desfazer não é opinião do usuário sobre os símbolos: a legenda volta a valer.
        outro = self.levantar()
        self.assertEqual(outro['resumo']['biblioteca']['novos'], 4)
        self.assertEqual(self.desfazer(outro).json['apagadas'], 6)
        self.assertIn(manual['id'], {m['id'] for m in self.marcas(arquivo)})
        self.assertEqual(self.get(f"/surveys/{outro['id']}").json['estado'], 'undone')

    def test_undo_gives_back_the_previous_state_of_a_block(self):
        arquivo = self.importar('PV1.dxf', plantas.desenho([('ACIONADOR', 20, 20)], {'ACIONADOR': 'quadrado'}))
        antes = self.marcas(arquivo)[0]
        r = self.levantar()
        self.assertEqual(self.marcas(arquivo)[0]['status'], 'confirmed')
        self.assertEqual(self.desfazer(r).json['restauradas'], 1)
        depois = self.marcas(arquivo)[0]
        self.assertEqual({k: depois[k] for k in ('id', 'category_id', 'status', 'attrs')}, {k: antes[k] for k in ('id', 'category_id', 'status', 'attrs')})

    def test_cancel_changes_nothing_and_resume_finishes(self):
        arquivo = self.importar('TER.pdf', TERREO)
        with self.executor.motor:              # Com o motor ocupado, o levantamento espera.
            corrida = self.iniciar().json['id']
            self.assertEqual(self.iniciar().status_code, 409)
            self.assertEqual(self.get(f'/projects/{self.projeto}/surveys').json['ativo']['id'], corrida)
            self.assertEqual(self.delete(f'/surveys/{corrida}').status_code, 200)
        self.assertEqual((self.esperar(corrida)['estado'], self.marcas(arquivo), self.amostras()), ('cancelled', [], []))
        evento = self.get(f'/projects/{self.projeto}/audit').json[0]
        self.assertEqual((evento['action'], evento['author']), ('survey.cancel', 'Usuário'))
        self.assertEqual(self.delete(f'/surveys/{corrida}').status_code, 409)
        self.assertEqual(self.post(f'/surveys/{corrida}/resume').status_code, 202)
        self.assertEqual(self.esperar(corrida, ('completed', 'failed'))['resumo']['total']['confirmados'], 7)

    def test_a_run_cut_by_closing_the_program_can_continue(self):
        arquivo = self.importar('TER.pdf', TERREO)
        r = self.levantar()
        self.desfazer(r)
        with closing(sqlite3.connect(self.pasta/'quantitativos.sqlite3')) as db:
            db.execute("UPDATE survey_runs SET status='running',summary_json=NULL")
            db.execute('DELETE FROM survey_changes')
            db.commit()
        self.abrir()
        lista = self.get(f'/projects/{self.projeto}/surveys').json
        self.assertEqual((lista['ativo'], lista['anteriores'][0]['estado']), (None, 'interrupted'))
        self.assertEqual(self.post(f"/surveys/{r['id']}/resume").status_code, 202)
        self.esperar(r['id'], ('completed',))
        self.assertEqual(sum(self.por_equipamento(arquivo, 'confirmed').values()), 7)

    def test_a_failure_writes_nothing_and_says_why(self):
        arquivo = self.importar('TER.pdf', TERREO)
        (self.pasta/'files'/arquivo/'original.pdf').write_bytes(PAVIMENTO)
        r = self.esperar(self.iniciar().json['id'])
        self.assertEqual((r['estado'], self.marcas(arquivo)), ('failed', []))
        self.assertIn('foi alterado', r['andamento']['rotulo'])

    def test_scope_limits_what_is_surveyed(self):
        terreo, pv1 = self.importar('SDAI-EX-1005-TER-R00.pdf', TERREO), self.importar('SDAI-EX-1006-PV1-R00.pdf', PAVIMENTO)
        self.assertEqual(self.levantar(tipo='pavimento', pavimento='Pavimento 1')['resumo']['total']['confirmados'], 4)
        self.assertEqual((self.marcas(terreo), len(self.marcas(pv1))), ([], 4))
        self.assertEqual(self.levantar(tipo='planta', arquivo=terreo, pagina=0)['escopo']['nome'], 'SDAI-EX-1005-TER-R00.pdf')
        for errado in (dict(tipo='pavimento', pavimento='Cobertura'), dict(tipo='planta', arquivo=terreo, pagina=9), dict(tipo='planta', arquivo='x', pagina=0), dict(tipo='planta'), dict(tipo='tudo')):
            self.assertEqual(self.iniciar(**errado).status_code, 400, errado)
        self.assertEqual(self.post(f'/projects/{self.projeto}/surveys').status_code, 400)
        lista = self.get(f'/projects/{self.projeto}/surveys').json
        self.assertEqual([(p['nome'], p['paginas']) for p in lista['pavimentos']], [('Térreo', 1), ('Pavimento 1', 1)])
        self.assertEqual(len(lista['anteriores']), 2)

    def test_a_symbol_with_a_neighbour_touching_goes_to_the_inspector(self):
        # Avisador com uma caixa encostada embaixo: o desenho está inteiro, mas há traço a mais no quadro.
        arquivo = self.importar('TER.pdf', plantas.planta(PONTOS+[('avisador', 450, 300), ('caixa', 450, 311)]))
        r = self.levantar()
        self.assertEqual(self.por_equipamento(arquivo, 'confirmed'), {'SDAI-001': 4, 'SDAI-003': 1, 'SDAI-004': 1, 'SDAI-005': 1})
        [quase] = [m for m in self.marcas(arquivo) if m['status'] == 'pending']
        parecer = quase['attrs']['survey']
        self.assertEqual((quase['category_id'], round(quase['x']*plantas.LARGURA), parecer['regras']), ('SDAI-004', 450, ['quase-igual']))
        self.assertIn('traços a mais em volta', parecer['motivo'])
        self.assertEqual((quase['attrs']['quase'], parecer['confianca']), (True, .6))
        self.assertEqual(r['resumo']['total']['revisar'], 1)

    def test_a_sheet_without_legend_uses_the_legend_of_the_others(self):
        self.importar('SDAI-EX-1005-TER-R00.pdf', TERREO)
        sem = self.importar('SDAI-EX-1006-PV1-R00.pdf', plantas.planta([('detector', 200, 200), ('detector', 400, 200)], legenda=()))
        self.levantar()
        self.assertEqual(self.por_equipamento(sem, 'confirmed'), {'SDAI-001': 2})
        self.assertIn('outra planta', self.marcas(sem)[0]['attrs']['survey']['motivo'])

    def test_without_legend_or_samples_the_references_only_suggest(self):
        arquivo = self.importar('TER.pdf', plantas.planta([('referencia', 200, 200), ('referencia', 400, 200), ('acionador', 600, 600)], legenda=()))
        r = self.levantar()
        self.assertEqual([(m['category_id'], m['status'], m['attrs']['survey']['regras']) for m in self.marcas(arquivo)], [('SDAI-001', 'pending', ['so-referencia'])]*2)
        self.assertIn('Sem legenda lida', r['resumo']['plantas'][0]['avisos'][0])

    def test_a_legend_symbol_removed_by_the_user_does_not_come_back(self):
        arquivo = self.importar('TER.pdf', TERREO)
        self.levantar()
        amostra = next(a for a in self.amostras() if a['category_id'] == 'SDAI-005')
        self.assertEqual(self.delete(f"/projects/{self.projeto}/templates/{amostra['id']}").status_code, 200)
        self.levantar()
        self.assertNotIn('SDAI-005', {a['category_id'] for a in self.amostras()})
        central = next(m for m in self.marcas(arquivo) if m['category_id'] == 'SDAI-005')
        self.assertEqual((central['status'], central['attrs']['survey']['regras']), ('pending', ['nao-encontrado']))

    def test_dxf_uses_blocks_legend_and_previous_choices(self):
        blocos = {'SIMB_A': 'circulo', 'SIMB_B': 'quadrado', 'DET_FUMACA': 'triangulo', 'CADEIRA': 'triangulo', 'XYZ': 'circulo'}
        arquivo = self.importar('PV1.dxf', plantas.desenho(
            [('SIMB_A', 20, 20), ('SIMB_A', 60, 20), ('SIMB_B', 20, 60), ('DET_FUMACA', 100, 20), ('CADEIRA', 100, 60), ('XYZ', 140, 20), ('XYZ', 140, 60)], blocos, layers=(),
            legenda=[('SIMB_A', 'DETECTOR DE FUMAÇA', 200, 100), ('SIMB_B', 'ACIONADOR MANUAL', 200, 90), ('DET_FUMACA', 'DETECTOR DE TEMPERATURA', 200, 80)]))
        planta = self.levantar()['resumo']['plantas'][0]
        self.assertEqual(self.por_equipamento(arquivo, 'confirmed'), {'SDAI-001': 2, 'SDAI-003': 1, 'SDAI-002': 1})
        self.assertEqual((planta['ignorados'], {i['bloco']: i['quantidade'] for i in planta['sem_equipamento']}), ({'legenda': 3}, {'CADEIRA': 1, 'XYZ': 2}))
        # O usuário diz o que é um bloco XYZ: o outro entra no próximo levantamento.
        xyz = [m for m in self.marcas(arquivo) if m['block'] == 'XYZ']
        self.mudar(xyz[0], category_id='SDAI-010', status='confirmed')
        self.levantar()
        outro = next(m for m in self.marcas(arquivo) if m['id'] == xyz[1]['id'])
        self.assertEqual((outro['category_id'], outro['status']), ('SDAI-010', 'confirmed'))

    def test_labels_of_the_project_point_to_missing_symbols(self):
        self.post(f'/projects/{self.projeto}/nomenclature-rules', dict(pattern='DF-#', category_id='SDAI-001', family='SDAI'))
        arquivo = self.importar('TER.pdf', plantas.planta(PONTOS, extras=[('DF-09', 500, 300)]))
        self.levantar()
        texto = [m for m in self.marcas(arquivo) if m['attrs']['survey']['metodo'] == 'texto']
        self.assertEqual([(m['category_id'], m['status'], m['attrs']['nomenclature_validation']['code']) for m in texto], [('SDAI-001', 'pending', 'DF-09')])
        self.assertIn('não foi reconhecido', texto[0]['attrs']['survey']['motivo'])
        detector = next(m for m in self.marcas(arquivo) if m['category_id'] == 'SDAI-001' and m not in texto)
        self.assertEqual(detector['attrs']['nomenclature_validation']['outcome'], 'matched')

    def test_export_shows_origin_score_and_reason(self):
        arquivo = self.importar('TER.pdf', TERREO)
        self.post(f'/files/{arquivo}/marks', dict(page=0, x=.5, y=.9, category_id='SDAI-010', status='confirmed'))
        self.levantar()
        livro = load_workbook(io.BytesIO(self.get(f'/projects/{self.projeto}/export.xlsx').data))
        cabeca, *linhas = [[c.value for c in linha] for linha in livro['Ocorrências confirmadas']]
        linhas = [dict(zip(cabeca, linha)) for linha in linhas]
        self.assertEqual({l['Levantamento'] for l in linhas}, {'Automático', 'Manual'})
        automatica = next(l for l in linhas if l['Levantamento'] == 'Automático')
        self.assertGreaterEqual(automatica['Confiança'], .9)
        self.assertIn('símbolo da legenda', automatica['Motivo'])
        cabeca, *linhas = [[c.value for c in linha] for linha in livro['Histórico']]
        self.assertEqual(cabeca[-2:], ['Quem', 'Motivo'])
        self.assertEqual({l[-2] for l in linhas}, {'Usuário', 'Contador (regras)', 'Inspetor (regras)', 'Aprovador (regras)'})

    def test_a_search_is_not_a_decision_of_the_user(self):
        """Bloco achado por Buscar iguais e ainda pendente continua aberto ao levantamento; confirmado, não."""
        arquivo = self.importar('PV1.dxf', plantas.desenho([('ACIONADOR', 20, 20), ('ACIONADOR', 60, 20)], {'ACIONADOR': 'quadrado'}))
        corpo = dict(category_id='SDAI-003', sources=[dict(block='ACIONADOR', layer='SDAI')], sample=self.marcas(arquivo)[0]['id'])
        previa = self.post(f'/files/{arquivo}/auto-count-cad/preview', corpo).json
        self.assertEqual(self.post(f'/files/{arquivo}/auto-count-cad', dict(corpo, preview_token=previa['preview_token'])).json['found'], 2)
        self.mudar(self.marcas(arquivo)[0], status='rejected')
        self.levantar()
        self.assertEqual([m['status'] for m in self.marcas(arquivo)], ['rejected', 'confirmed'])

    def test_settings_of_each_stage_are_checked(self):
        url = f'/projects/{self.projeto}/settings'
        for errado in (dict(validador='outro'), dict(contador='claude'), dict(agente_usd=0), dict(agente_segundos=5), dict(agente_segundos='60')):
            self.assertEqual(self.patch(url, errado).status_code, 400, errado)
        self.assertEqual(self.patch(url, dict(validador='claude', agente_usd=2.5)).json['validador'], 'claude')


class MigracaoTest(unittest.TestCase):
    def test_a_base_from_the_previous_version_keeps_its_data_and_gets_a_backup(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as pasta:
            banco = Path(pasta)/'quantitativos.sqlite3'
            init(banco)
            with closing(sqlite3.connect(banco)) as db:
                db.executescript("""DROP INDEX audit_project;DROP TABLE survey_changes;DROP TABLE survey_runs;
                    ALTER TABLE audit DROP COLUMN author;ALTER TABLE audit DROP COLUMN reason;ALTER TABLE audit DROP COLUMN run_id;
                    ALTER TABLE symbol_templates DROP COLUMN origin;
                    INSERT INTO projects(id,name,created) VALUES('p','Antigo','2026-01-01');
                    INSERT INTO audit(project_id,action,entity_id,before_json,after_json,created) VALUES('p','project.create','p','null','{}','2026-01-01');
                    INSERT INTO files(id,project_id,name,kind,sha256,path,status,metadata,created) VALUES('f','p','a.pdf','pdf','x','a.pdf','ready','{}','2026-01-01');
                    INSERT INTO symbol_templates(id,project_id,file_id,page,category_id,x,y,width,height,created) VALUES('t','p','f',0,'SDAI-001',.1,.1,.1,.1,'2026-01-01');""")
                db.commit()
            cliente = create_app(pasta).test_client()
            evento = cliente.get('/api/v1/projects/p/audit').json[-1]
            self.assertEqual((evento['action'], evento['author'], evento['reason'], evento['run_id']), ('project.create', 'Usuário', None, None))
            self.assertEqual(cliente.get('/api/v1/projects/p/templates').json[0]['origin'], 'amostra')
            self.assertEqual(cliente.get('/api/v1/projects/p/surveys').json['anteriores'], [])
            self.assertTrue(list(Path(pasta).rglob('*.zip')))


class EtapasTest(unittest.TestCase):
    BASE = dict(planta='p', pagina=0, pavimento='Térreo', equipamento='SDAI-001', x=.5, y=.5, metodo='vetor', simbolo='s', medidas={'size_pt': 14.}, etiqueta=None, marcacao=None,
                motivo='Igual.', confianca=.95, origem='regra', versao_do_agente='1')
    NOMES = {'SDAI-001': 'Detector de fumaça', 'SDAI-003': 'Acionador manual', 'SDAI-004': 'Avisador', 'SDAI-005': 'Central de alarme'}

    def candidato(self, id, **campos):
        return contracts.registro('candidato', **{**self.BASE, 'id': id, **campos})

    def contexto(self, ocorrencias=(), **planta):
        base = dict(id='p', pagina=0, nome='planta.pdf', pavimento='Térreo', tipo='pdf', arquivo=['x.pdf', 'sha'], largura=1000., altura=1000., areas=[], pontos_por_metro=None, leitura=None)
        return contracts.entrada('contexto', plantas={'p:0': {**base, **planta}}, ocorrencias={'p:0': list(ocorrencias)}, simbolos={}, nomes=self.NOMES, aprovados={}, cache=None)

    def validar(self, candidatos, contexto=None):
        saida = contracts.conferir('parecer', validator.validar(candidatos, contexto or self.contexto()), [c['id'] for c in candidatos])
        return {p['candidato']: (p['resultado'], p['regras']) for p in saida}

    def test_records_outside_the_contract_are_refused(self):
        bom = self.candidato('1')
        self.assertEqual(contracts.conferir('candidato', [bom], ['1']), [bom])
        self.assertEqual(json.loads(json.dumps(bom)), bom)
        for ruim in (dict(bom, versao=2), dict(bom, confianca=1.2), dict(bom, motivo=' '), dict(bom, origem='eu'), dict(bom, extra=1), {k: v for k, v in bom.items() if k != 'x'}):
            with self.assertRaises(contracts.ForaDoContrato):
                contracts.conferir('candidato', [ruim])
        for itens, esperados in (([bom, bom], None), ([bom], ['1', '2']), ([bom], ['2']), ((bom,), None)):
            with self.assertRaises(contracts.ForaDoContrato):
                contracts.conferir('candidato', itens, esperados)

    def test_validator_rules(self):
        c = self.candidato
        self.assertEqual(self.validar([c('1'), c('2', x=.501)]), {'1': ('valido', ['sem-objecao']), '2': ('rejeitado', ['repetido'])})
        r = self.validar([c('1'), c('2', equipamento='SDAI-003', confianca=.80)])
        self.assertEqual((r['1'][0], r['2']), ('valido', ('rejeitado', ['mesmo-lugar'])))
        r = self.validar([c('1'), c('2', equipamento='SDAI-003', confianca=.94)])
        self.assertEqual((r['1'], r['2'][0]), (('suspeito', ['mesmo-lugar']), 'rejeitado'))
        marca = dict(id='m', x=.5, y=.5, equipamento='SDAI-001', status='confirmed', decidida=True)
        for mudanca, esperado in ((dict(), ('rejeitado', ['ja-marcado'])), (dict(status='rejected'), ('rejeitado', ['excluido-antes'])),
                                  (dict(equipamento='SDAI-003'), ('rejeitado', ['sobreposto'])),
                                  (dict(equipamento='SDAI-003', status='pending', decidida=False), ('suspeito', ['sobreposto']))):
            self.assertEqual(self.validar([c('1')], self.contexto([dict(marca, **mudanca)]))['1'], esperado, mudanca)
        fora = self.contexto(leitura=dict(util=dict(x=0, y=0, width=.4, height=1)))
        self.assertEqual(self.validar([c('1')], fora)['1'], ('suspeito', ['fora-da-planta']))
        etiqueta = dict(codigo='AM-01', padrao='AM-#', distancia_pt=1., equipamentos=['SDAI-003'])
        self.assertEqual(self.validar([c('1', etiqueta=etiqueta)])['1'], ('suspeito', ['etiqueta']))
        self.assertEqual(self.validar([c('1', equipamento='SDAI-005'), c('2', equipamento='SDAI-005', x=.8)]),
                         {'1': ('suspeito', ['quantidade']), '2': ('suspeito', ['quantidade'])})

    def test_call_point_without_a_sounder_nearby(self):
        c, metro = self.candidato, self.contexto(pontos_por_metro=10.)
        r = self.validar([c('1', equipamento='SDAI-003'), c('2', equipamento='SDAI-004', x=.54), c('3', equipamento='SDAI-003', x=.9)], metro)
        self.assertEqual((r['1'][0], r['3']), ('valido', ('suspeito', ['sem-avisador'])))
        self.assertEqual(self.validar([c('1', equipamento='SDAI-003')], metro)['1'][0], 'valido')   # Sem símbolo de avisador, não cobra.

    def test_confirmer_policy(self):
        parecer = lambda id, resultado, confianca: contracts.registro('parecer', candidato=id, resultado=resultado, regras=['x'], motivo='Motivo.', confianca=confianca,
                                                                      origem='regra', versao_do_agente='1')
        saida = confirmer.confirmar([parecer('a', 'valido', .9), parecer('b', 'valido', .89), parecer('c', 'suspeito', 1.), parecer('d', 'rejeitado', 1.)],
                                    contracts.entrada('politica', limiar=.9))
        self.assertEqual([d['acao'] for d in contracts.conferir('decisao', saida, 'abcd')], ['confirmar', 'revisar', 'revisar', 'rejeitar'])

    def test_names(self):
        catalogo = [dict(id=i, name=n) for i, n in {**self.NOMES, 'SDAI-002': 'Detector de temperatura', 'SDAI-011': 'Detector de duto', 'X': 'Detector de gás GLP'}.items()]
        for texto, esperado in (('DETECTOR ÓPTICO DE FUMAÇA PONTUAL', 'SDAI-001'), ('Sensor térmico', 'SDAI-002'), ('DETECTOR DE FUMAÇA PARA DUTO', 'SDAI-011'), ('ACINADOR MANUAL', 'SDAI-003'),
                                ('SIRENE COM ESTROBO', 'SDAI-004'), ('DETECTOR DE GÁS GLP', 'X'), ('DETECTOR', None), ('CENTRAL DE BATERIAS DO SISTEMA DE ALARME', None), ('LUMINÁRIA', None)):
            self.assertEqual(names.equipamento(texto, catalogo), esperado, texto)


if __name__ == '__main__':
    unittest.main()
