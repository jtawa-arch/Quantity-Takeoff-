"""Pavimentos: sugestão pelo arquivo, ordem, migração, quantitativo e exportação."""
import io
import json
import tempfile
import unittest
from pathlib import Path

import fitz
from openpyxl import load_workbook

from bauen import floors
from bauen.app import create_app
from bauen.db import connect

H = {'X-Bauen-Client': '1'}


class SuggestionTest(unittest.TestCase):
    def test_file_code_gives_the_floor(self):
        for name, floor in {
            'SDAI-EX-1005-TER-R00.pdf': 'Térreo', 'SDAI-EX-1005-PV1-R00.dxf': 'Pavimento 1',
            'SDAI-EX-1005-SS1-R00.pdf': 'Subsolo 1', 'SDAI-EX-1005-COB-R00.dwg': 'Cobertura',
            'OUR-CNT-EX-1005-TER-R00.pdf': 'Térreo', 'sdai_ex_1005_pv02_r01.pdf': 'Pavimento 2',
            'Planta baixa - 1º Pavimento.pdf': 'Pavimento 1', 'Térreo.pdf': 'Térreo',
            'BB-00300-SEL-PB-MAK-103-00-1-DETALHAMENTO.pdf': '', 'ESTACIONAMENTO.pdf': '', 'planta.pdf': '',
        }.items():
            with self.subTest(name):
                self.assertEqual(floors.suggest(name), floor)

    def test_written_names_share_one_spelling(self):
        for text, floor in {'terreo': 'Térreo', '2° pav.': 'Pavimento 2', 'PAVIMENTO 02': 'Pavimento 2',
                            '1º subsolo': 'Subsolo 1', 'cobertura': 'Cobertura'}.items():
            self.assertEqual(floors.known(text)[0], floor)
        names = ['Subsolo 2', 'Subsolo 1', 'Térreo', 'Mezanino', 'Pavimento 1', 'Pavimento 10', 'Cobertura']
        self.assertEqual(sorted(reversed(names), key=lambda name: floors.known(name)[1]), names)


class FloorsTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.data = Path(self.temp.name)/'data'
        self.open()
        self.project = self.c.post('/api/v1/projects', headers=H, json={'name': 'Obra'}).json['id']
        self.drawn = 0

    def tearDown(self):
        self.temp.cleanup()

    def open(self):
        app = create_app(self.data)
        app.testing = True
        self.app, self.c = app, app.test_client()

    def upload(self, name, status=201, **form):
        self.drawn += 1
        with fitz.open() as doc:
            doc.new_page(width=600, height=400).draw_circle((100, 100), 5+self.drawn)
            raw = doc.tobytes()
        answer = self.c.post(f'/api/v1/projects/{self.project}/files', headers=H, data={'file': (io.BytesIO(raw), name), **form})
        self.assertEqual(answer.status_code, status, answer.json)
        return answer.json.get('id') or answer.json

    def files(self):
        return self.c.get(f'/api/v1/projects/{self.project}/files').json

    def shown(self):
        return [(f['pavimento'], f['name']) for f in self.files()]

    def move(self, id, floor, status=200, **more):
        version = next(f['version'] for f in self.files() if f['id'] == id)
        answer = self.c.patch(f'/api/v1/files/{id}', headers=H, json={'version': version, 'pavimento': floor, **more})
        self.assertEqual(answer.status_code, status, answer.json)
        return answer.json

    def mark(self, file, category, status='confirmed', times=1):
        for n in range(times):
            answer = self.c.post(f'/api/v1/files/{file}/marks', headers=H,
                                 json={'page': 0, 'x': .1+.01*n, 'y': .5, 'category_id': category, 'status': status})
            self.assertEqual(answer.status_code, 201, answer.json)

    def test_import_suggests_and_the_user_decides(self):
        answer = self.c.get(f'/api/v1/projects/{self.project}/floors?file=SDAI-EX-1005-PV1-R00.pdf').json
        self.assertEqual(answer['suggestion'], 'Pavimento 1')
        self.assertEqual(answer['options'], ['Subsolo 2', 'Subsolo 1', 'Térreo', 'Mezanino', *(f'Pavimento {n}' for n in range(1, 6)), 'Cobertura'])
        self.upload('SDAI-EX-1005-COB-R00.pdf')
        self.upload('SDAI-EX-1005-PV1-R00.pdf', pavimento='Pavimento 7')
        self.upload('SDAI-EX-1005-TER-R00.pdf', pavimento='')
        self.upload('SDAI-EX-1005-SS1-R00.pdf', pavimento='1º subsolo')
        self.upload('detalhes.pdf', pavimento='Casa de máquinas', depois_de='Cobertura')
        self.assertEqual(self.shown(), [
            ('Subsolo 1', 'SDAI-EX-1005-SS1-R00.pdf'), ('Pavimento 7', 'SDAI-EX-1005-PV1-R00.pdf'),
            ('Cobertura', 'SDAI-EX-1005-COB-R00.pdf'), ('Casa de máquinas', 'detalhes.pdf'), ('', 'SDAI-EX-1005-TER-R00.pdf')])
        # A lista vai até um pavimento além do maior já usado.
        options = self.c.get(f'/api/v1/projects/{self.project}/floors').json
        self.assertEqual(options['options'][-4:], ['Pavimento 7', 'Pavimento 8', 'Cobertura', 'Casa de máquinas'])
        self.assertEqual(options['in_use'], ['Subsolo 1', 'Pavimento 7', 'Cobertura', 'Casa de máquinas'])
        # Um pavimento recusado não deixa arquivo para trás.
        before = sorted((self.data/'files').iterdir())
        self.upload('outra.pdf', 400, pavimento='x'*61)
        self.upload('outra.pdf', 400, pavimento='Ático', depois_de='Não existe')
        self.assertEqual(sorted((self.data/'files').iterdir()), before)

    def test_move_between_floors_keeps_one_order(self):
        ground, first, extra, other = (self.upload(name) for name in ('A-B-C-TER.pdf', 'A-B-C-PV1.pdf', 'x.pdf', 'y.pdf'))
        self.move(extra, 'Pátio técnico', depois_de='Térreo')
        self.move(other, 'PATIO TECNICO')  # Mesmo nome, outra grafia: mesmo pavimento.
        self.assertEqual([floor for floor, _ in self.shown()], ['Térreo', 'Pátio técnico', 'Pátio técnico', 'Pavimento 1'])
        # Mudar a posição leva todas as plantas do pavimento.
        self.move(extra, 'Pátio técnico', depois_de='Pavimento 1')
        self.assertEqual([floor for floor, _ in self.shown()], ['Térreo', 'Pavimento 1', 'Pátio técnico', 'Pátio técnico'])
        self.move(extra, 'Pátio técnico', depois_de='')
        self.assertEqual(self.shown()[0][0], 'Pátio técnico')
        self.move(first, 'Sem pavimento')
        self.assertEqual(self.shown()[-1], ('', 'A-B-C-PV1.pdf'))
        self.move(ground, 'x'*61, 400)
        self.move(ground, 5, 400)
        self.assertEqual(self.c.patch(f'/api/v1/files/{ground}', headers=H, json={'version': 99, 'pavimento': 'Cobertura'}).status_code, 409)
        history = [(json.loads(r['before_json'])['pavimento'], json.loads(r['after_json'])['pavimento'])
                   for r in self.c.get(f'/api/v1/projects/{self.project}/audit').json if r['action'] == 'file.floor']
        self.assertEqual(history[0], ('Pavimento 1', ''))
        self.assertEqual(history[-1], ('', 'Pátio técnico'))

    def test_older_base_is_backed_up_and_filled(self):
        ids = [self.upload(name) for name in ('SDAI-EX-1005-PV1-R00.pdf', 'SDAI-EX-1005-TER-R00.pdf', 'planta.pdf')]
        self.mark(ids[0], 'SDAI-001', times=2)
        with connect(self.app.config['DB_PATH']) as db:
            for column in ('pavimento', 'pavimento_ordem'):
                db.execute(f'ALTER TABLE files DROP COLUMN {column}')
            db.execute('DELETE FROM audit')
        self.open()
        self.assertEqual(len(list((self.data/'backups').glob('*.zip'))), 1)
        self.assertEqual(self.shown(), [('Térreo', 'SDAI-EX-1005-TER-R00.pdf'), ('Pavimento 1', 'SDAI-EX-1005-PV1-R00.pdf'), ('', 'planta.pdf')])
        self.assertEqual(len(self.c.get(f'/api/v1/files/{ids[0]}/marks').json), 2)
        self.assertEqual([r['action'] for r in self.c.get(f'/api/v1/projects/{self.project}/audit').json], ['file.floor']*2)
        # Na abertura seguinte nada muda: a escolha do usuário fica.
        self.move(ids[1], 'Cobertura')
        self.open()
        self.assertEqual(self.shown()[1], ('Cobertura', 'SDAI-EX-1005-TER-R00.pdf'))
        self.assertEqual(len(list((self.data/'backups').glob('*.zip'))), 1)

    def survey(self):
        first, ground, again, loose, _ = (self.upload(name) for name in (
            'A-B-C-PV1.pdf', 'A-B-C-TER.pdf', 'A-B-C-TER-2.pdf', 'geral.pdf', 'A-B-C-COB.pdf'))
        self.mark(first, 'SDAI-001', times=3)
        self.mark(first, 'SDAI-003', 'pending')
        self.mark(ground, 'SDAI-001', times=2)
        self.mark(again, 'SDAI-001', 'pending', times=4)
        self.mark(loose, 'SDAI-005')

    def test_quantities_by_floor_add_up_to_the_project(self):
        self.survey()
        answer = self.c.get(f'/api/v1/projects/{self.project}/quantities').json
        got = [(f['pavimento'], f['files'], [(i['id'], i['confirmed'], i['pending']) for i in f['items']]) for f in answer['floors']]
        self.assertEqual(got, [('Térreo', 2, [('SDAI-001', 2, 4)]), ('Pavimento 1', 1, [('SDAI-003', 0, 1), ('SDAI-001', 3, 0)]),
                               ('Cobertura', 1, []), ('', 1, [('SDAI-005', 1, 0)])])
        self.assertEqual({i['id']: (i['confirmed'], i['pending']) for i in answer['items']},
                         {'SDAI-001': (5, 4), 'SDAI-003': (0, 1), 'SDAI-005': (1, 0)})

    def export(self, format='xlsx', status=200, **query):
        answer = self.c.get(f'/api/v1/projects/{self.project}/export.{format}', query_string=query)
        self.assertEqual(answer.status_code, status)
        if format == 'json' or status != 200:
            return answer
        return load_workbook(io.BytesIO(answer.data)), answer.headers['Content-Disposition']

    def test_export_has_a_section_per_floor_and_follows_the_filter(self):
        self.survey()
        book, name = self.export()
        self.assertIn('BAUEN-quantitativos.xlsx', name)
        rows = [[cell.value for cell in row] for row in book['Por pavimento'].iter_rows()]
        self.assertEqual(rows, [
            ['Pavimento', 'Código externo', 'Equipamento', 'Unidade', 'Confirmados', 'Pendentes'],
            ['Térreo', 'SDAI-001', 'Detector de fumaça', 'un', 2, 4], ['Total · Térreo', None, None, None, 2, 4],
            ['Pavimento 1', 'SDAI-003', 'Acionador manual', 'un', 0, 1], ['Pavimento 1', 'SDAI-001', 'Detector de fumaça', 'un', 3, 0],
            ['Total · Pavimento 1', None, None, None, 3, 1], ['Total · Cobertura', None, None, None, 0, 0],
            ['Sem pavimento', 'SDAI-005', 'Central de alarme', 'un', 1, 0], ['Total · Sem pavimento', None, None, None, 1, 0],
            ['Total do projeto', None, None, None, 6, 5]])
        self.assertEqual([c.value for c in book['Ocorrências confirmadas']['O']], ['Pavimento', 'Térreo', 'Térreo', *['Pavimento 1']*3, None])
        self.assertIn(('Pavimento', 'Todos'), [tuple(c.value for c in row) for row in book['Critérios e arquivos'].iter_rows()])

        book, name = self.export(pavimento='Pavimento 1')
        self.assertIn('BAUEN-quantitativos-pavimento-1.xlsx', name)
        self.assertEqual([[c.value for c in row] for row in book['Quantitativo confirmado'].iter_rows(min_row=2)], [['SDAI-001', 'SDAI', 'Detector de fumaça', 'un', 3]])
        self.assertEqual([c.value for c in book['Por pavimento']['A']], ['Pavimento', 'Pavimento 1', 'Pavimento 1', 'Total · Pavimento 1'])
        details = [tuple(c.value for c in row) for row in book['Critérios e arquivos'].iter_rows()]
        self.assertIn(('Pavimento', 'Só Pavimento 1'), details)
        self.assertEqual([value for field, value in details if field == 'Arquivo'], ['A-B-C-PV1.pdf'])

        data = self.export('json', pavimento='').json
        self.assertEqual(([f['name'] for f in data['files']], data['floor_filter'], [i['quantity'] for i in data['items']]), (['geral.pdf'], '', [1]))
        self.assertIsNone(self.export('json').json['floor_filter'])
        self.export(status=404, pavimento='Subsolo 9')

    def repeat(self, floor, times, status=200):
        answer = self.c.patch(f'/api/v1/projects/{self.project}/floors', headers=H, json={'pavimento': floor, 'repeticoes': times})
        self.assertEqual(answer.status_code, status, answer.json)
        return answer.json

    def quantities(self):
        return self.c.get(f'/api/v1/projects/{self.project}/quantities').json

    def test_repeated_floor_counts_once_on_its_own_and_times_in_the_total(self):
        self.survey()
        self.assertEqual(self.repeat('pavimento 1', 3), {'pavimento': 'Pavimento 1', 'repeticoes': 3})
        answer = self.quantities()
        # O pavimento mostra o que a planta tem, uma vez; o total do projeto multiplica.
        self.assertEqual([(f['pavimento'], f['repeticoes']) for f in answer['floors']], [('Térreo', 1), ('Pavimento 1', 3), ('Cobertura', 1), ('', 1)])
        self.assertEqual([(i['id'], i['confirmed'], i['pending']) for i in answer['floors'][1]['items']], [('SDAI-003', 0, 1), ('SDAI-001', 3, 0)])
        self.assertEqual({i['id']: (i['confirmed'], i['pending']) for i in answer['items']},
                         {'SDAI-001': (11, 4), 'SDAI-003': (0, 3), 'SDAI-005': (1, 0)})
        self.assertEqual(self.c.get(f'/api/v1/projects/{self.project}/summary').json, answer['items'])
        history = [(json.loads(r['before_json']), json.loads(r['after_json']))
                   for r in self.c.get(f'/api/v1/projects/{self.project}/audit').json if r['action'] == 'floor.repeat']
        self.assertEqual(history, [({'pavimento': 'Pavimento 1', 'repeticoes': 1}, {'pavimento': 'Pavimento 1', 'repeticoes': 3})])
        # Só pavimento do projeto, e um número inteiro de 1 a 999.
        for floor, times in [('Subsolo 9', 2), ('', 2), ('Sem pavimento', 2), (None, 2), ('Térreo', 0), ('Térreo', 1000),
                             ('Térreo', True), ('Térreo', 2.5), ('Térreo', '2')]:
            with self.subTest(floor=floor, times=times):
                self.repeat(floor, times, 400)
        self.assertEqual(self.c.patch(f'/api/v1/projects/{self.project}/floors', headers=H, json={'pavimento': 'Térreo'}).status_code, 400)
        # Mudar outro ajuste do projeto não apaga as repetições.
        self.assertEqual(self.c.patch(f'/api/v1/projects/{self.project}/settings', headers=H, json={'threshold': .95}).status_code, 200)
        self.assertEqual(self.quantities()['floors'][1]['repeticoes'], 3)

    def test_repetition_belongs_to_the_floor_and_goes_back_to_one(self):
        self.survey()
        self.repeat('Pavimento 1', 3)
        names = {f['name']: f['id'] for f in self.files()}
        # A planta que entra no pavimento conta as mesmas vezes.
        self.move(names['geral.pdf'], 'Pavimento 1')
        self.assertEqual({i['id']: i['confirmed'] for i in self.quantities()['items']}['SDAI-005'], 3)
        # Vazio por um tempo, o pavimento guarda a repetição.
        self.move(names['geral.pdf'], '')
        self.move(names['A-B-C-PV1.pdf'], 'Térreo')
        self.assertNotIn('Pavimento 1', [f['pavimento'] for f in self.quantities()['floors']])
        self.move(names['A-B-C-PV1.pdf'], 'Pavimento 1')
        self.assertEqual(self.quantities()['floors'][1]['repeticoes'], 3)
        self.assertEqual(self.repeat('Pavimento 1', 1)['repeticoes'], 1)
        answer = self.quantities()
        self.assertEqual(answer['floors'][1]['repeticoes'], 1)
        self.assertEqual({i['id']: (i['confirmed'], i['pending']) for i in answer['items']},
                         {'SDAI-001': (5, 4), 'SDAI-003': (0, 1), 'SDAI-005': (1, 0)})
        self.assertEqual([r['action'] for r in self.c.get(f'/api/v1/projects/{self.project}/audit').json].count('floor.repeat'), 2)
        # Nome livre escrito de outro jeito é o mesmo pavimento, como em todo o sistema.
        times = lambda: {f['pavimento']: f['repeticoes'] for f in self.quantities()['floors']}
        self.move(names['geral.pdf'], 'Bloco tipo A')
        self.assertEqual(self.repeat('bloco tipo a', 4), {'pavimento': 'Bloco tipo A', 'repeticoes': 4})
        self.move(names['geral.pdf'], '')
        self.move(names['geral.pdf'], 'BLOCO TIPO A')
        self.assertEqual(times()['BLOCO TIPO A'], 4)
        self.assertEqual(self.repeat('Bloco Tipo A', 2), {'pavimento': 'BLOCO TIPO A', 'repeticoes': 2})
        self.move(names['geral.pdf'], '')
        self.move(names['geral.pdf'], 'Bloco tipo A')
        self.assertEqual(times()['Bloco tipo A'], 2)
        self.repeat('Bloco tipo A', 1)
        self.assertEqual(times()['Bloco tipo A'], 1)

    def test_export_shows_one_floor_the_repetitions_and_the_total(self):
        self.survey()
        self.repeat('Pavimento 1', 3)
        book, _ = self.export()
        rows = [[cell.value for cell in row] for row in book['Por pavimento'].iter_rows()]
        self.assertEqual(rows, [
            ['Pavimento', 'Código externo', 'Equipamento', 'Unidade', 'Confirmados', 'Pendentes', 'Repetições', 'Total confirmados', 'Total pendentes'],
            ['Térreo', 'SDAI-001', 'Detector de fumaça', 'un', 2, 4, 1, 2, 4], ['Total · Térreo', None, None, None, 2, 4, 1, 2, 4],
            ['Pavimento 1', 'SDAI-003', 'Acionador manual', 'un', 0, 1, 3, 0, 3], ['Pavimento 1', 'SDAI-001', 'Detector de fumaça', 'un', 3, 0, 3, 9, 0],
            ['Total · Pavimento 1', None, None, None, 3, 1, 3, 9, 3], ['Total · Cobertura', None, None, None, 0, 0, 1, 0, 0],
            ['Sem pavimento', 'SDAI-005', 'Central de alarme', 'un', 1, 0, 1, 1, 0], ['Total · Sem pavimento', None, None, None, 1, 0, 1, 1, 0],
            ['Total do projeto', None, None, None, None, None, None, 12, 7]])
        self.assertEqual([[c.value for c in row] for row in book['Quantitativo confirmado'].iter_rows(min_row=2)],
                         [['SDAI-001', 'SDAI', 'Detector de fumaça', 'un', 11], ['SDAI-005', 'SDAI', 'Central de alarme', 'un', 1]])
        details = [tuple(c.value for c in row) for row in book['Critérios e arquivos'].iter_rows()]
        self.assertIn(('Pavimento repetido', 'Pavimento 1: 3 vezes'), details)
        self.assertIn('multiplicada pelas repetições', dict(details)['Critério'])
        # As ocorrências continuam uma por linha: a repetição não inventa pontos.
        self.assertEqual(book['Ocorrências confirmadas'].max_row, 7)

        data = self.export('json').json
        self.assertEqual([(f['pavimento'], f['repeticoes']) for f in data['floors']], [('Térreo', 1), ('Pavimento 1', 3), ('Cobertura', 1), ('', 1)])
        self.assertEqual({i['external_item_id']: i['quantity'] for i in data['items']}, {'SDAI-001': 11, 'SDAI-005': 1})
        self.assertEqual(data['floors'][1]['items'][1]['quantity'], 3)
        # O filtro de um pavimento repetido sai multiplicado; o de um pavimento comum, como antes.
        book, _ = self.export(pavimento='Pavimento 1')
        self.assertEqual([[c.value for c in row] for row in book['Quantitativo confirmado'].iter_rows(min_row=2)], [['SDAI-001', 'SDAI', 'Detector de fumaça', 'un', 9]])
        self.assertEqual(book['Por pavimento'].max_column, 9)
        book, _ = self.export(pavimento='Térreo')
        self.assertEqual(book['Por pavimento'].max_column, 6)
        self.assertNotIn('multiplicada', self.export('json', pavimento='Térreo').json['quantity_rule'])

    def test_project_without_floors_keeps_the_previous_workbook(self):
        self.mark(self.upload('planta.pdf'), 'SDAI-001')
        book, _ = self.export()
        self.assertNotIn('Por pavimento', book.sheetnames)
        self.assertEqual(len(book.sheetnames), 7)


if __name__ == '__main__':
    unittest.main()
