"""Pavimentos: sugestão pelo arquivo, ordem, migração, quantitativo e exportação."""
import io
import json
import tempfile
import unittest
from pathlib import Path

import ezdxf
import fitz
from openpyxl import Workbook, load_workbook

from bauen import exports, floors, pavimento_tipo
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
            'SDAI-EX-1005-TIP-R00.pdf': 'Pavimento tipo', 'SDAI-EX-1005-TIP1-R00.pdf': 'Pavimento tipo 1', 'Planta Tipo 2.pdf': 'Pavimento tipo 2',
        }.items():
            with self.subTest(name):
                self.assertEqual(floors.suggest(name), floor)

    def test_written_names_share_one_spelling(self):
        for text, floor in {'terreo': 'Térreo', '2° pav.': 'Pavimento 2', 'PAVIMENTO 02': 'Pavimento 2',
                            '1º subsolo': 'Subsolo 1', 'cobertura': 'Cobertura', 'pav. tipo 02': 'Pavimento tipo 2', 'tipo 0': 'Pavimento tipo'}.items():
            self.assertEqual(floors.known(text)[0], floor)
        names = ['Subsolo 2', 'Subsolo 1', 'Térreo', 'Mezanino', 'Pavimento 1', 'Pavimento 10', 'Pavimento tipo', 'Pavimento tipo 2', 'Cobertura']
        self.assertEqual(sorted(reversed(names), key=lambda name: floors.known(name)[1]), names)

    def test_a_name_the_project_already_uses_stays(self):
        # 'Tipo 1' escrito à mão antes de o sistema conhecer o nome: a planta nova vai para ele.
        with tempfile.TemporaryDirectory() as folder:
            app = create_app(Path(folder)/'data')
            client = app.test_client()
            project = client.post('/api/v1/projects', headers=H, json={'name': 'Obra'}).json['id']
            with connect(app.config['DB_PATH']) as db:
                db.execute("INSERT INTO files(id,project_id,name,kind,sha256,path,status,metadata,created,pavimento,pavimento_ordem)"
                           " VALUES('a',?,'a.pdf','pdf','x','a','ready','{}','2026',?,?)", (project, 'Tipo 1', 300))
                self.assertEqual(floors.place(db, project, 'TIPO 1'), ('Tipo 1', 300))
                self.assertEqual(floors.place(db, project, 'tipo 2'), ('Pavimento tipo 2', 100002))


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
        # Fora dos usuais, o sugerido entra na lista, no seu lugar: a escolha já vem marcada.
        for file, suggested, before in (('SDAI-EX-1005-TIP1-R00.pdf', 'Pavimento tipo 1', 'Cobertura'), ('SDAI-EX-1005-PV12-R00.pdf', 'Pavimento 12', 'Cobertura')):
            answer = self.c.get(f'/api/v1/projects/{self.project}/floors?file={file}').json
            self.assertEqual(answer['suggestion'], suggested)
            self.assertEqual(answer['options'][answer['options'].index(suggested)+1], before)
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

    def test_many_plants_are_suggested_at_once(self):
        # A importação de várias plantas pergunta de uma vez o pavimento e a disciplina de cada arquivo.
        names = ['SDAI-EX-1005-TER-R00.pdf', 'SDAI-EX-1005-PV12-R00.pdf', 'detalhes.pdf', 'SDAI-EX-1005-TIP1-R00.pdf']
        answer = self.c.get(f'/api/v1/projects/{self.project}/floors', query_string=[('file', name) for name in names]).json
        self.assertEqual([(f['name'], f['suggestion'], f['discipline']) for f in answer['files']],
                         [(names[0], 'Térreo', 'SDAI'), (names[1], 'Pavimento 12', 'SDAI'), (names[2], '', 'SDAI'), (names[3], 'Pavimento tipo 1', 'SDAI')])
        self.assertEqual((answer['suggestion'], answer['discipline']), ('Térreo', 'SDAI'))
        # Os sugeridos fora dos usuais entram todos na lista, cada um no seu lugar.
        self.assertEqual(answer['options'][-3:], ['Pavimento 12', 'Pavimento tipo 1', 'Cobertura'])
        # Um arquivo só responde como antes, e a lista para no limite de uma importação.
        self.assertNotIn('files', self.c.get(f'/api/v1/projects/{self.project}/floors?file=x.pdf').json)
        many = self.c.get(f'/api/v1/projects/{self.project}/floors', query_string=[('file', f'p{n}.pdf') for n in range(150)]).json
        self.assertEqual(len(many['files']), 100)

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
        self.assertEqual(self.repeat('pavimento 1', 3), {'pavimento': 'Pavimento 1', 'repeticoes': 3, 'intervalo': None})
        answer = self.quantities()
        # O pavimento mostra o que a planta tem, uma vez; o total do projeto multiplica.
        self.assertEqual([(f['pavimento'], f['repeticoes']) for f in answer['floors']], [('Térreo', 1), ('Pavimento 1', 3), ('Cobertura', 1), ('', 1)])
        self.assertEqual([(i['id'], i['confirmed'], i['pending']) for i in answer['floors'][1]['items']], [('SDAI-003', 0, 1), ('SDAI-001', 3, 0)])
        self.assertEqual({i['id']: (i['confirmed'], i['pending']) for i in answer['items']},
                         {'SDAI-001': (11, 4), 'SDAI-003': (0, 3), 'SDAI-005': (1, 0)})
        self.assertEqual(self.c.get(f'/api/v1/projects/{self.project}/summary').json, answer['items'])
        history = [(json.loads(r['before_json']), json.loads(r['after_json']))
                   for r in self.c.get(f'/api/v1/projects/{self.project}/audit').json if r['action'] == 'floor.repeat']
        self.assertEqual(history, [({'pavimento': 'Pavimento 1', 'repeticoes': 1, 'intervalo': None},
                                    {'pavimento': 'Pavimento 1', 'repeticoes': 3, 'intervalo': None})])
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
        self.assertEqual(self.repeat('bloco tipo a', 4), {'pavimento': 'Bloco tipo A', 'repeticoes': 4, 'intervalo': None})
        self.move(names['geral.pdf'], '')
        self.move(names['geral.pdf'], 'BLOCO TIPO A')
        self.assertEqual(times()['BLOCO TIPO A'], 4)
        self.assertEqual(self.repeat('Bloco Tipo A', 2), {'pavimento': 'BLOCO TIPO A', 'repeticoes': 2, 'intervalo': None})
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
        # O pavimento repetido tem a sua aba: um pavimento, as repetições e o total de todos eles.
        self.assertEqual(book.sheetnames[2], 'Pavimento 1 (×3)')
        self.assertEqual([[c.value for c in row] for row in book['Pavimento 1 (×3)'].iter_rows(min_row=2)],
                         [['SDAI-003', 'Acionador manual', 'un', 0, 1, 3, 0, 3], ['SDAI-001', 'Detector de fumaça', 'un', 3, 0, 3, 9, 0],
                          ['Total · Pavimento 1', None, None, 3, 1, 3, 9, 3]])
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

    def tipo(self, floor, times, span, status=200):
        answer = self.c.patch(f'/api/v1/projects/{self.project}/floors', headers=H, json={'pavimento': floor, 'repeticoes': times, 'intervalo': span})
        self.assertEqual(answer.status_code, status, answer.json)
        return answer.json

    def test_floor_type_goes_from_one_floor_to_another_in_the_building(self):
        self.survey()
        typical, _, _ = (self.upload(name) for name in ('A-B-C-TIP.pdf', 'A-B-C-PV11.pdf', 'A-B-C-SS1.pdf'))
        self.mark(typical, 'SDAI-001', times=2)
        order = lambda: [f['pavimento'] for f in self.quantities()['floors']]
        self.assertEqual(order(), ['Subsolo 1', 'Térreo', 'Pavimento 1', 'Pavimento 11', 'Pavimento tipo', 'Cobertura', ''])
        # Do 2º ao 10º: conta 9 vezes e entra na sequência do prédio, no lugar do 2º pavimento.
        self.assertEqual(self.tipo('pavimento tipo', 9, {'de': 2, 'ate': 10}), {'pavimento': 'Pavimento tipo', 'repeticoes': 9, 'intervalo': {'de': 2, 'ate': 10}})
        self.assertEqual(order(), ['Subsolo 1', 'Térreo', 'Pavimento 1', 'Pavimento tipo', 'Pavimento 11', 'Cobertura', ''])
        floor = self.quantities()['floors'][3]
        self.assertEqual((floor['repeticoes'], floor['intervalo'], floor['items'][0]['confirmed']), (9, {'de': 2, 'ate': 10}, 2))
        self.assertEqual({i['id']: i['confirmed'] for i in self.quantities()['items']}['SDAI-001'], 5+2*9)
        # Outra planta do tipo fica no mesmo lugar. Andares não seguidos (só os pares) contam menos vezes.
        self.upload('A-B-C-TIP-2.pdf')
        self.assertEqual(order()[3], 'Pavimento tipo')
        self.assertEqual(self.tipo('Pavimento tipo', 5, {'de': 2, 'ate': 10})['repeticoes'], 5)
        # Sem intervalo na troca, ele fica; com 1, sai, e o tipo volta ao seu lugar.
        self.assertEqual(self.repeat('Pavimento tipo', 4)['intervalo'], {'de': 2, 'ate': 10})
        self.assertEqual(self.repeat('Pavimento tipo', 1), {'pavimento': 'Pavimento tipo', 'repeticoes': 1, 'intervalo': None})
        self.assertEqual(order()[4], 'Pavimento tipo')
        # Apagar só o intervalo deixa as vezes.
        self.tipo('Pavimento tipo', 9, {'de': 2, 'ate': 10})
        self.assertEqual(self.tipo('Pavimento tipo', 9, None), {'pavimento': 'Pavimento tipo', 'repeticoes': 9, 'intervalo': None})
        self.assertEqual(order()[4], 'Pavimento tipo')
        # Subsolo com intervalo fica onde está.
        self.tipo('Subsolo 1', 3, {'de': 1, 'ate': 3})
        self.assertEqual(order()[0], 'Subsolo 1')
        # Do 1º ao 999º, o primeiro antes do último, e as vezes cabem no intervalo.
        for times, span in [(9, {'de': 10, 'ate': 2}), (9, {'de': 2, 'ate': 2}), (10, {'de': 2, 'ate': 10}), (1, {'de': 2, 'ate': 10}),
                            (9, {'de': 0, 'ate': 8}), (9, {'de': 2, 'ate': 1000}), (9, {'de': '2', 'ate': 10}), (9, {'de': True, 'ate': 10}),
                            (9, [2, 10]), (9, {'de': 2, 'ate': 10, 'x': 1}), (9, 'do 2º ao 10º')]:
            with self.subTest(times=times, span=span):
                self.tipo('Pavimento tipo', times, span, 400)
        self.assertEqual(self.c.patch(f'/api/v1/projects/{self.project}/floors', headers=H,
                                      json={'pavimento': 'Pavimento tipo', 'repeticoes': 2, 'outro': 1}).status_code, 400)
        history = [json.loads(r['after_json']) for r in self.c.get(f'/api/v1/projects/{self.project}/audit').json if r['action'] == 'floor.repeat']
        self.assertIn({'pavimento': 'Pavimento tipo', 'repeticoes': 9, 'intervalo': {'de': 2, 'ate': 10}}, history)

    def test_floor_takes_the_name_the_plant_gives(self):
        self.survey()
        typical, again, eleventh = (self.upload(name) for name in ('A-B-C-TIP.pdf', 'A-B-C-TIP-2.pdf', 'A-B-C-PV11.pdf'))
        self.mark(typical, 'SDAI-001', times=2)
        self.tipo('Pavimento tipo', 4, {'de': 7, 'ate': 10})
        floor = lambda: {f['id']: (f['pavimento'], f['pavimento_repeticoes'], f['pavimento_intervalo']) for f in self.files()}
        # A lista de plantas diz, em cada uma, de qual a qual pavimento ela vale e quantas vezes conta.
        self.assertEqual([floor()[id] for id in (typical, again, eleventh)], [('Pavimento tipo', 4, {'de': 7, 'ate': 10})]*2+[('Pavimento 11', 1, None)])
        self.assertEqual({(times, span) for name, times, span in floor().values() if not name}, {(1, None)})
        change = lambda **body: self.c.patch(f'/api/v1/projects/{self.project}/floors', headers=H, json={
            'pavimento': 'Pavimento tipo', 'repeticoes': 4, 'intervalo': {'de': 7, 'ate': 10}, **body})
        # Pavimento tipo passa a Pavimento tipo 1, como a planta diz: todas as plantas, as vezes e o intervalo vão juntos.
        answer = change(nome='pavimento tipo 01')
        self.assertEqual((answer.status_code, answer.json), (200, {'pavimento': 'Pavimento tipo 1', 'repeticoes': 4, 'intervalo': {'de': 7, 'ate': 10}}))
        self.assertEqual([floor()[id] for id in (typical, again)], [('Pavimento tipo 1', 4, {'de': 7, 'ate': 10})]*2)
        self.assertEqual([f['pavimento'] for f in self.quantities()['floors']], ['Térreo', 'Pavimento 1', 'Pavimento tipo 1', 'Pavimento 11', 'Cobertura', ''])
        self.assertEqual({i['id']: i['confirmed'] for i in self.quantities()['items']}['SDAI-001'], 5+2*4)
        with connect(self.app.config['DB_PATH']) as db:
            settings = json.loads(db.execute('SELECT settings FROM projects WHERE id=?', (self.project,)).fetchone()['settings'])
        self.assertEqual((settings['repeticoes'], settings['intervalos']), ({'Pavimento tipo 1': 4}, {'Pavimento tipo 1': [7, 10]}))
        audit = lambda action: [(json.loads(r['before_json']), json.loads(r['after_json']))
                                for r in self.c.get(f'/api/v1/projects/{self.project}/audit').json if r['action'] == action]
        self.assertEqual(audit('floor.rename'), [({'pavimento': 'Pavimento tipo'}, {'pavimento': 'Pavimento tipo 1'})])
        self.assertEqual(len(audit('floor.repeat')), 1)
        # O nome de outro pavimento, nome vazio e a troca com repetições erradas não mudam nada.
        for body in ({'nome': 'Pavimento 11'}, {'nome': ''}, {'nome': None}, {'nome': 'Pavimento tipo 2', 'repeticoes': 9}):
            with self.subTest(body=body):
                self.assertEqual(change(**{'pavimento': 'Pavimento tipo 1', **body}).status_code, 400)
        self.assertEqual([floor()[id] for id in (typical, again, eleventh)], [('Pavimento tipo 1', 4, {'de': 7, 'ate': 10})]*2+[('Pavimento 11', 1, None)])
        # O mesmo nome escrito de outro jeito não é troca. Sem intervalo, o nome conhecido vai para o seu lugar.
        self.assertEqual(change(pavimento='Pavimento tipo 1', nome='PAVIMENTO TIPO 1').json['pavimento'], 'Pavimento tipo 1')
        self.assertEqual(len(audit('floor.rename')), 1)
        self.assertEqual(self.c.patch(f'/api/v1/projects/{self.project}/floors', headers=H,
                                      json={'pavimento': 'Pavimento 11', 'repeticoes': 1, 'nome': 'Pavimento 12'}).json['pavimento'], 'Pavimento 12')
        self.assertEqual([f['pavimento'] for f in self.quantities()['floors']][3:5], ['Pavimento 12', 'Cobertura'])

    def test_export_has_a_sheet_for_each_repeated_floor(self):
        self.survey()
        typical = self.upload('A-B-C-TIP1.pdf')
        self.mark(typical, 'SDAI-001', times=2)
        self.mark(typical, 'SDAI-003', 'pending')
        self.tipo('Pavimento tipo 1', 10, {'de': 1, 'ate': 10})
        self.repeat('Térreo', 2)
        book, _ = self.export()
        self.assertEqual(book.sheetnames[:4], ['Quantitativo confirmado', 'Por pavimento', 'Térreo (×2)', 'Tipo 1 (1º ao 10º)'])
        self.assertEqual([[c.value for c in row] for row in book['Tipo 1 (1º ao 10º)'].iter_rows()], [
            ['Código externo', 'Equipamento', 'Unidade', 'Um pavimento: confirmados', 'Um pavimento: pendentes', 'Repetições', 'Total confirmados', 'Total pendentes'],
            ['SDAI-003', 'Acionador manual', 'un', 0, 1, 10, 0, 10], ['SDAI-001', 'Detector de fumaça', 'un', 2, 0, 10, 20, 0],
            ['Total · Pavimento tipo 1 (1º ao 10º)', None, None, 2, 1, 10, 20, 10]])
        self.assertIn('Total · Pavimento 10 (Tipo 1)', [c.value for c in book['Por pavimento']['A']])
        details = [tuple(c.value for c in row) for row in book['Critérios e arquivos'].iter_rows()]
        self.assertIn(('Pavimento repetido', 'Pavimento tipo 1 (1º ao 10º): 10 vezes'), details)
        self.assertIn(('Pavimento repetido', 'Térreo: 2 vezes'), details)
        data = self.export('json').json
        self.assertEqual([(f['pavimento'], f['repeticoes'], f['intervalo']) for f in data['floors']], [
            ('Térreo', 2, None), ('Pavimento 1', 1, None), ('Pavimento tipo 1', 10, {'de': 1, 'ate': 10}), ('Cobertura', 1, None), ('', 1, None)])
        self.assertEqual({i['external_item_id']: i['quantity'] for i in data['items']}['SDAI-001'], 2*2+3+2*10)
        # Só o pavimento do filtro tem a sua aba.
        self.assertEqual(self.export(pavimento='Pavimento 1')[0].sheetnames[2], 'Ocorrências confirmadas')

    def test_typical_floor_is_one_section_for_each_floor_it_serves(self):
        ground, typical = self.upload('A-B-C-TER.pdf'), self.upload('A-B-C-TIP1.pdf')
        self.mark(ground, 'SDAI-001')
        self.mark(typical, 'SDAI-001', times=2)
        self.mark(typical, 'SDAI-003', 'pending')
        self.tipo('Pavimento tipo 1', 4, {'de': 7, 'ate': 10})
        book, _ = self.export()
        rows = [[c.value for c in row] for row in book['Por pavimento'].iter_rows()]
        # Do 7º ao 10º: o Pavimento 7, 8, 9 e 10, cada um com a mesma planta, e o total é a soma de todos.
        self.assertEqual(rows[0], ['Pavimento', 'Código externo', 'Equipamento', 'Unidade', 'Confirmados', 'Pendentes'])
        self.assertEqual([r[0] for r in rows if r[0].startswith('Total')],
                         ['Total · Térreo', *(f'Total · Pavimento {n} (Tipo 1)' for n in range(7, 11)), 'Total do projeto'])
        self.assertEqual(rows[rows.index(['Total · Pavimento 8 (Tipo 1)', None, None, None, 2, 1])-2:][:2], [
            ['Pavimento 8 (Tipo 1)', 'SDAI-003', 'Acionador manual', 'un', 0, 1], ['Pavimento 8 (Tipo 1)', 'SDAI-001', 'Detector de fumaça', 'un', 2, 0]])
        self.assertEqual(rows[-1], ['Total do projeto', None, None, None, 1+2*4, 4])
        self.assertTrue({r[0] for r in rows[1:]}.isdisjoint({'Pavimento tipo 1', 'Pavimento tipo 1 (7º ao 10º)'}))
        # A aba do tipo continua com um pavimento, as repetições e o total.
        self.assertIn('Tipo 1 (7º ao 10º)', book.sheetnames)
        # Com menos vezes que andares não se sabe quais: fica uma seção só, com as repetições.
        self.tipo('Pavimento tipo 1', 2, {'de': 7, 'ate': 10})
        rows = [[c.value for c in row] for row in self.export()[0]['Por pavimento'].iter_rows()]
        self.assertEqual(rows[0][-3:], ['Repetições', 'Total confirmados', 'Total pendentes'])
        self.assertEqual([r[0] for r in rows if r[0].startswith('Total')], ['Total · Térreo', 'Total · Pavimento tipo 1 (7º ao 10º)', 'Total do projeto'])
        self.assertEqual(exports.served({'pavimento': 'Subsolo 1', 'repeticoes': 2, 'intervalo': {'de': 1, 'ate': 2}}), ['Subsolo 1 (Subsolo 1)', 'Subsolo 2 (Subsolo 1)'])

    def test_one_floor_of_the_typical_floor_exports_alone(self):
        ground, typical = self.upload('A-B-C-TER.pdf'), self.upload('A-B-C-TIP1.pdf')
        self.mark(ground, 'SDAI-001')
        self.mark(typical, 'SDAI-001', times=2)
        self.mark(typical, 'SDAI-003', 'pending')
        self.tipo('Pavimento tipo 1', 4, {'de': 7, 'ate': 10})
        # O 8º do tipo do 7º ao 10º: a planta do tipo, uma vez, com o nome do andar.
        book, name = self.export(pavimento='Pavimento tipo 1', andar='8')
        self.assertIn('BAUEN-quantitativos-pavimento-8-tipo-1.xlsx', name)
        self.assertEqual([[c.value for c in row] for row in book['Por pavimento'].iter_rows()], [
            ['Pavimento', 'Código externo', 'Equipamento', 'Unidade', 'Confirmados', 'Pendentes'],
            ['Pavimento 8 (Tipo 1)', 'SDAI-003', 'Acionador manual', 'un', 0, 1], ['Pavimento 8 (Tipo 1)', 'SDAI-001', 'Detector de fumaça', 'un', 2, 0],
            ['Total · Pavimento 8 (Tipo 1)', None, None, None, 2, 1]])
        self.assertEqual([[c.value for c in row] for row in book['Quantitativo confirmado'].iter_rows(min_row=2)], [['SDAI-001', 'SDAI', 'Detector de fumaça', 'un', 2]])
        self.assertNotIn('Tipo 1 (7º ao 10º)', book.sheetnames)
        details = [tuple(c.value for c in row) for row in book['Critérios e arquivos'].iter_rows()]
        self.assertIn(('Pavimento', 'Só Pavimento 8 (Tipo 1)'), details)
        self.assertNotIn('Pavimento repetido', [field for field, _ in details])
        data = self.export('json', pavimento='Pavimento tipo 1', andar='8').json
        self.assertEqual((data['floor_filter'], data['floor_number']), ('Pavimento tipo 1', 8))
        self.assertEqual([(f['pavimento'], f['andar'], f['repeticoes'], f['intervalo']) for f in data['floors']], [('Pavimento tipo 1', 8, 1, {'de': 7, 'ate': 10})])
        self.assertEqual([(i['external_item_id'], i['quantity']) for i in data['items']], [('SDAI-001', 2)])
        self.assertIsNone(self.export('json').json['floor_number'])
        # O tipo inteiro continua multiplicado.
        self.assertEqual(self.export('json', pavimento='Pavimento tipo 1').json['items'], [{'external_item_id': 'SDAI-001', 'discipline': 'SDAI', 'description': 'Detector de fumaça', 'unit': 'un', 'quantity': 8}])
        # Andar que o tipo não atende, pavimento sem intervalo, andar sem pavimento ou que não é número.
        self.export(status=404, pavimento='Pavimento tipo 1', andar='11')
        self.export(status=404, pavimento='Térreo', andar='1')
        self.export(status=400, andar='8')
        for andar in ('', 'oito', '8.0', '-8', '²', '1000'):
            with self.subTest(andar=andar):
                self.export(status=400, pavimento='Pavimento tipo 1', andar=andar)
        history = [json.loads(r['after_json']) for r in self.c.get(f'/api/v1/projects/{self.project}/audit').json if r['action'] == 'project.export']
        self.assertIn({'format': 'xlsx', 'confirmed': 2, 'pavimento': 'Pavimento tipo 1', 'andar': 8}, history)
        # Com menos vezes que andares não se sabe quais: nenhum andar sai sozinho.
        self.tipo('Pavimento tipo 1', 2, {'de': 7, 'ate': 10})
        self.export(status=404, pavimento='Pavimento tipo 1', andar='8')

    def test_sheet_names_fit_in_excel(self):
        book = Workbook()
        book.create_sheet('Tipo 1 (1º ao 10º)')
        self.assertEqual(exports.tab({'pavimento': 'Pavimento tipo 1', 'repeticoes': 10, 'intervalo': {'de': 1, 'ate': 10}}, book), 'Tipo 1 (1º ao 10º) 2')
        self.assertEqual(exports.tab({'pavimento': 'Casa/máquinas: bloco [A]', 'repeticoes': 2, 'intervalo': None}, book), 'Casa-máquinas- bloco -A- (×2)')
        self.assertEqual(len(exports.tab({'pavimento': 'x'*60, 'repeticoes': 2, 'intervalo': None}, book)), 31)

    def upload_text(self, name, *lines):
        with fitz.open() as doc:
            page = doc.new_page(width=600, height=400)
            page.draw_circle((100, 100), 10)
            for n, line in enumerate(lines):
                page.insert_text((60, 300+16*n), line, fontsize=12)
            raw = doc.tobytes()
        answer = self.c.post(f'/api/v1/projects/{self.project}/files', headers=H, data={'file': (io.BytesIO(raw), name)})
        self.assertEqual(answer.status_code, 201, answer.json)
        return answer.json

    def test_title_of_the_plant_says_it_is_a_floor_type(self):
        imported = self.upload_text('planta.pdf', 'PLANTA DO PAVIMENTO TIPO 1', '(1º AO 10º PAVIMENTO)', 'ESCALA 1:50')
        read = imported['pavimento_tipo']
        self.assertEqual({key: read[key] for key in ('pavimento', 'intervalo', 'repeticoes', 'onde')},
                         {'pavimento': 'Pavimento tipo 1', 'intervalo': {'de': 1, 'ate': 10}, 'repeticoes': 10, 'onde': ['titulo']})
        self.assertTrue(read['trecho'].startswith('PLANTA DO PAVIMENTO TIPO 1') and '1º AO 10º' in read['trecho'], read['trecho'])
        # A leitura fica com a planta; quem importa confirma ou corrige.
        self.assertEqual(self.c.get(f"/api/v1/files/{imported['id']}/pavimento-tipo").json, {'pavimento_tipo': read})
        self.assertEqual(next(f for f in self.files() if f['id'] == imported['id'])['metadata']['pavimento_tipo'], read)
        # A projeção do tipo na planta do térreo e a planta sem título não são tipo.
        self.assertIsNone(self.upload_text('terreo.pdf', 'PLANTA DO TÉRREO', 'PROJEÇÃO PAVIMENTO TIPO')['pavimento_tipo'])
        self.assertIsNone(self.upload_text('vazia.pdf')['pavimento_tipo'])
        # Planta importada antes da leitura, ou com uma leitura que não achou nada: lê na hora.
        for stored in ({}, {'pavimento_tipo': None}):
            with connect(self.app.config['DB_PATH']) as db:
                meta = json.loads(db.execute('SELECT metadata FROM files WHERE id=?', (imported['id'],)).fetchone()['metadata'])
                meta.pop('pavimento_tipo', None)
                db.execute('UPDATE files SET metadata=? WHERE id=?', (json.dumps({**meta, **stored}), imported['id']))
            self.assertEqual(self.c.get(f"/api/v1/files/{imported['id']}/pavimento-tipo").json, {'pavimento_tipo': read})

    def upload_sheet(self, name, rotation, desenho, carimbo):
        """Folha com um título sobre o desenho e outro no carimbo, no canto de baixo à direita da folha como
        ela aparece na tela: com rotação de 90 ou 270, a folha em pé no arquivo fica deitada."""
        with fitz.open() as doc:
            page = doc.new_page(width=400, height=600) if rotation in (90, 270) else doc.new_page(width=600, height=400)
            page.set_rotation(rotation)
            page.draw_circle((100, 100), 10)
            for text, (x, y), size in ((desenho, (.07, .5), 14), (carimbo, (.55, .9), 7)):
                page.insert_text(fitz.Point(page.rect.width*x, page.rect.height*y)*page.derotation_matrix, text, fontsize=size, rotate=rotation)
            raw = doc.tobytes()
        answer = self.c.post(f'/api/v1/projects/{self.project}/files', headers=H, data={'file': (io.BytesIO(raw), name)})
        self.assertEqual(answer.status_code, 201, answer.json)
        return answer.json['pavimento_tipo']

    def test_title_block_says_which_floors_the_plant_serves(self):
        title = 'PLANTA BAIXA - TIPO 1  DO 7° PAVIMENTO ATÉ 10° PAVIMENTO'
        # O desenho só diz que é tipo; o carimbo diz de qual a qual pavimento: vale o carimbo, também na folha girada.
        for rotation in (0, 90, 180, 270):
            with self.subTest(rotation=rotation):
                read = self.upload_sheet(f'folha-{rotation}.pdf', rotation, 'PLANTA BAIXA - PAVIMENTO TIPO', title)
                self.assertEqual((read['pavimento'], read['intervalo'], read['repeticoes'], read['onde']),
                                 ('Pavimento tipo 1', {'de': 7, 'ate': 10}, 4, ['carimbo']))
                self.assertEqual(' '.join(read['trecho'].split()), ' '.join(title.split()))
        # Os dois dizem o mesmo: a leitura diz que achou nos dois lugares.
        self.assertEqual(self.upload_sheet('folha.pdf', 270, title, title)['onde'], ['titulo', 'carimbo'])

    def test_title_of_a_cad_drawing_is_read_too(self):
        drawing = ezdxf.new()
        space = drawing.modelspace()
        space.add_line((0, 0), (100, 50))
        space.add_text('PAVIMENTO TIPO', height=2.5).set_placement((10, 10))
        space.add_text('(2º AO 15º PAVIMENTO)', height=2.5).set_placement((10, 6))
        text = io.StringIO()
        drawing.write(text)
        answer = self.c.post(f'/api/v1/projects/{self.project}/files', headers=H,
                             data={'file': (io.BytesIO(text.getvalue().encode()), 'planta.dxf')})
        self.assertEqual(answer.status_code, 201, answer.json)
        self.assertEqual(answer.json['pavimento_tipo'], {'pavimento': 'Pavimento tipo', 'intervalo': {'de': 2, 'ate': 15}, 'repeticoes': 14,
                                                         'trecho': 'PAVIMENTO TIPO (2º AO 15º PAVIMENTO)', 'onde': ['titulo']})

    def test_title_block_of_a_cad_drawing(self):
        # Sem folha, o carimbo é o canto de baixo à direita da área dos textos de cada layout.
        drawing = ezdxf.new()
        space = drawing.modelspace()
        space.add_line((0, 0), (400, 300))
        space.add_text('PLANTA BAIXA - PAVIMENTO TIPO', height=5).set_placement((10, 280))
        space.add_text('LEGENDA', height=3).set_placement((10, 40))
        space.add_text('TÍTULO DA PRANCHA', height=2).set_placement((300, 30))
        space.add_text('PLANTA BAIXA - TIPO 2 DO 11° PAVIMENTO ATÉ 20° PAVIMENTO', height=2.5).set_placement((300, 24))
        found = pavimento_tipo.from_dxf(drawing)
        self.assertEqual((found['pavimento'], found['intervalo'], found['repeticoes'], found['onde']),
                         ('Pavimento tipo 2', {'de': 11, 'ate': 20}, 10, ['carimbo']))


class ReadingTest(unittest.TestCase):
    """O título da planta diz se ela é de pavimento tipo e de qual a qual pavimento vale."""

    def read(self, *texts):
        found = pavimento_tipo.find([pavimento_tipo.Item(text, 0, (0, 20*n, 200, 20*n+12)) for n, text in enumerate(texts)])
        return found and (found['pavimento'], found['intervalo'] and (found['intervalo']['de'], found['intervalo']['ate']), found['repeticoes'])

    def test_titles_of_a_floor_type(self):
        for text, read in {
            'PLANTA BAIXA - TIPO 1  DO 7° PAVIMENTO ATÉ 10° PAVIMENTO': ('Pavimento tipo 1', (7, 10), 4),
            'PLANTA BAIXA – TIPO 1 DO 7° PAVIMENTO ATÉ O 10° PAVIMENTO': ('Pavimento tipo 1', (7, 10), 4),
            'PLANTA BAIXA TIPO 1 DO 7° PAVIMENTO ATÉ 10° PAVIMENTO': ('Pavimento tipo 1', (7, 10), 4),
            'PLANTA BAIXA: TIPO 2 - 11º AO 20º PAVIMENTO': ('Pavimento tipo 2', (11, 20), 10),
            'TIPO 1 DO 7° PAVIMENTO ATÉ 10° PAVIMENTO': ('Pavimento tipo 1', (7, 10), 4),
            'PAVIMENTO TIPO - 4 PAVIMENTOS': ('Pavimento tipo', None, 4),
            'PLANTA DO PAVIMENTO TIPO': ('Pavimento tipo', None, None),
            'PAVIMENTO TIPO 1 – 1º AO 10º PAVIMENTO': ('Pavimento tipo 1', (1, 10), 10),
            'PAV. TIPO (2º AO 15º)': ('Pavimento tipo', (2, 15), 14),
            'PLANTA DO 2º AO 10º PAVIMENTO (TIPO)': ('Pavimento tipo', (2, 10), 9),
            'PAVIMENTO TIPO 01 - 1°AO10° PAVTO': ('Pavimento tipo 1', (1, 10), 10),
            'TIPO 2 (11º AO 20º PAV.)': ('Pavimento tipo 2', (11, 20), 10),
            'PAVIMENTO TIPO (10X)': ('Pavimento tipo', None, 10),
            'PAVIMENTO TIPO PAR (2º, 4º, 6º E 8º)': ('Pavimento tipo par', None, 4),
            'PAVIMENTOS TIPO - 3º, 4º E 5º': ('Pavimento tipo', (3, 5), 3),
            'PLANTA DO PAVIMENTO TIPO BAIXO (2º AO 5º)': ('Pavimento tipo baixo', (2, 5), 4),
            'ANDAR TIPO': ('Pavimento tipo', None, None),
            'BLOCO 02 - PLANTA DO PAVIMENTO TIPO': ('Pavimento tipo', None, None),
            '01 PLANTA DO PAVIMENTO TIPO ESCALA 1:75 2105 NCN007-AUT-AP-2105-PLA-TIP-R02': ('Pavimento tipo', None, None),
            'PAVIMENTO TIPO - ESC 1/100': ('Pavimento tipo', None, None),
        }.items():
            with self.subTest(text):
                self.assertEqual(self.read(text), read)

    def test_what_only_mentions_the_floor_type(self):
        for text in ['PROJEÇÃO PAVIMENTO TIPO', 'ESC. 1:50 PLANTA DO 2° PAVIMENTO TIPO BAIXO', "CAIXA 4x2'' OU CONDULETE TIPO 'E'",
                     'PONTO PARA BOTÃO TIPO "QUEBRA VIDRO" EM CAIXA 4"x2" ou INDICADO EM PLANTA', 'VER PLANTA DO PAVIMENTO TIPO',
                     'PAVIMENTO TIPO: VER FOLHA 05', 'LUMINÁRIA TIPO 1 - 2 A 4 LÂMPADAS', 'PLANTA DO TÉRREO']:
            with self.subTest(text):
                self.assertIsNone(self.read(text))

    def test_the_range_can_be_just_below_the_title(self):
        self.assertEqual(self.read('PLANTA DO PAVIMENTO TIPO', '(1º AO 10º PAVIMENTO)'), ('Pavimento tipo', (1, 10), 10))
        # Área e pé-direito com vírgula decimal não são andares.
        self.assertEqual(self.read('PLANTA DO PAVIMENTO TIPO', 'TERRAÇO A= 1,27 m² PD= 2,50 m'), ('Pavimento tipo', None, None))
        far = [pavimento_tipo.Item('PLANTA DO PAVIMENTO TIPO', 0, (0, 0, 200, 12)), pavimento_tipo.Item('(1º AO 10º)', 0, (0, 300, 200, 312))]
        self.assertIsNone(pavimento_tipo.find(far)['intervalo'])
        other_page = [pavimento_tipo.Item('PLANTA DO PAVIMENTO TIPO', 0, (0, 0, 200, 12)), pavimento_tipo.Item('(1º AO 10º)', 1, (0, 14, 200, 26))]
        self.assertIsNone(pavimento_tipo.find(other_page)['intervalo'])
        # Com dois títulos, vale o que diz de qual a qual pavimento.
        self.assertEqual(self.read('PLANTA DO PAVIMENTO TIPO', 'xxxxxxxxxxxxxxxxxxxxxxxx', 'xxxxxxxxxxxxxxxxxxx', 'PAVIMENTO TIPO (2º AO 9º)'), ('Pavimento tipo', (2, 9), 8))


if __name__ == '__main__':
    unittest.main()
