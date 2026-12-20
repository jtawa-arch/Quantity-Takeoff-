"""A disciplina em uso limita telas, totais e exportação; o restante fica guardado."""
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import fitz
from openpyxl import load_workbook

from bauen.app import create_app
from bauen.db import connect
from bauen.nomenclature_codes import code_for
from bauen.signature import Matches

H = {'X-Bauen-Client': '1'}
WIDE = ('SDAI', 'TELECOM', 'CFTV')


class ScopeTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.data = Path(self.temp.name) / 'data'
        self.wide = self.open(WIDE)
        self.project = self.wide.post('/api/v1/projects', headers=H, json={'name': 'Obra'}).json['id']
        with fitz.open() as doc:
            doc.new_page(width=600, height=400).draw_circle((100, 100), 5)
            raw = doc.tobytes()
        self.file = self.wide.post(f'/api/v1/projects/{self.project}/files', headers=H,
                                   data={'file': (io.BytesIO(raw), 'planta.pdf')}).json['id']

    def tearDown(self):
        self.temp.cleanup()

    def open(self, disciplines=None):
        app = create_app(self.data, **({'disciplines': disciplines} if disciplines else {}))
        app.testing = True
        self.app = app
        return app.test_client()

    def add(self, client, category, x=.2, y=.3, status='confirmed'):
        return client.post(f'/api/v1/files/{self.file}/marks', headers=H,
                           json=dict(page=0, x=x, y=y, category_id=category, status=status))

    def test_catalog_is_sdai_only_and_new_equipment_keeps_the_discipline_field(self):
        sdai = self.open()
        self.assertEqual({c['discipline'] for c in sdai.get('/api/v1/catalog').json}, {'SDAI'})
        page = sdai.get('/').data.decode()
        self.assertNotIn('Equipamento ativo <span', page)   # O equipamento da marcação fica só na barra de Marcar.
        # O acervo opcional só tem botão quando está instalado.
        self.assertEqual('id="sheetsBtn"' in page, bool(sdai.get('/api/v1/reference-sheets').json))
        created = sdai.post('/api/v1/catalog', headers=H, json={'name': 'Sirene externa'})
        self.assertEqual(created.status_code, 201, created.json)
        item = next(c for c in sdai.get('/api/v1/catalog').json if c['id'] == created.json['id'])
        self.assertEqual(item['discipline'], 'SDAI')
        # Um equipamento por nome, sem diferenciar acento ou maiúscula.
        again = sdai.post('/api/v1/catalog', headers=H, json={'name': 'SIRENE  EXTERNA'})
        self.assertEqual((again.status_code, again.json['error']), (409, 'O equipamento "Sirene externa" já está no catálogo.'))
        for other in ('CFTV', '', None, 3, ['SDAI']):
            self.assertEqual(sdai.post('/api/v1/catalog', headers=H, json={'name': 'X', 'discipline': other}).status_code, 400)
        self.assertEqual({c['discipline'] for c in self.open(WIDE).get('/api/v1/catalog').json}, set(WIDE))

    def test_marks_of_other_disciplines_stay_stored_outside_screen_totals_and_export(self):
        kept = self.add(self.wide, 'CFTV-001').json
        self.add(self.wide, 'TEL-RJ45', .6, .6, 'pending')
        own = self.add(self.wide, 'SDAI-001', .4, .5).json
        sdai = self.open()
        self.assertEqual([m['id'] for m in sdai.get(f'/api/v1/files/{self.file}/marks').json], [own['id']])
        quantities = sdai.get(f'/api/v1/projects/{self.project}/quantities').json
        self.assertEqual([(i['id'], i['confirmed']) for i in quantities['items']], [('SDAI-001', 1)])
        self.assertEqual(quantities['out_of_scope'], 2)
        self.assertEqual(sdai.get(f'/api/v1/projects/{self.project}/summary').json, quantities['items'])
        exported = sdai.get(f'/api/v1/projects/{self.project}/export.json').json
        self.assertEqual([i['external_item_id'] for i in exported['items']], ['SDAI-001'])
        self.assertEqual([m['id'] for m in exported['occurrences']], [own['id']])
        self.assertEqual((exported['disciplines'], exported['out_of_scope_marks']), (['SDAI'], 2))
        book = load_workbook(io.BytesIO(sdai.get(f'/api/v1/projects/{self.project}/export.xlsx').data))
        criteria = {row[0].value: row[1].value for row in book['Critérios e arquivos'].iter_rows()}
        self.assertEqual(criteria['Disciplina'], 'SDAI')
        self.assertIn('2 marcações', criteria['Fora desta exportação'])
        # Nem edição direta nem uma área nova alteram o que está fora da tela.
        self.assertEqual(sdai.patch('/api/v1/marks', headers=H, json={
            'changes': [{'id': kept['id'], 'version': kept['version']}], 'updates': {'status': 'rejected'}}).status_code, 404)
        self.assertEqual(sdai.patch('/api/v1/marks', headers=H, json={
            'changes': [{'id': own['id'], 'version': own['version']}], 'updates': {'category_id': 'CFTV-001'}}).status_code, 400)
        self.assertEqual(self.add(sdai, 'CFTV-001', .8, .8).status_code, 400)
        zone = dict(page=0, name='Legenda', box=dict(x=0, y=0, width=1, height=1))
        preview = sdai.post(f'/api/v1/files/{self.file}/zones/preview', headers=H, json=zone).json
        self.assertEqual(preview['affected'], 1)
        sdai.post(f'/api/v1/files/{self.file}/zones', headers=H, json=dict(zone, preview_token=preview['preview_token']))
        everything = {m['id']: m for m in self.open(WIDE).get(f'/api/v1/files/{self.file}/marks').json}
        self.assertEqual(len(everything), 3)
        self.assertEqual((everything[kept['id']]['status'], everything[kept['id']]['version']), ('confirmed', 1))
        self.assertEqual(everything[own['id']]['status'], 'rejected')

    def test_unclassified_marks_remain_visible(self):
        with connect(self.app.config['DB_PATH']) as db:
            db.execute("""INSERT INTO marks(id,file_id,page,x,y,source,source_key,created,updated)
                          VALUES('cad',?,0,.1,.1,'cad','cad:1','now','now')""", (self.file,))
        sdai = self.open()
        self.assertEqual([m['id'] for m in sdai.get(f'/api/v1/files/{self.file}/marks').json], ['cad'])
        items = sdai.get(f'/api/v1/projects/{self.project}/quantities').json
        self.assertEqual((items['items'][0]['id'], items['items'][0]['pending'], items['out_of_scope']), (None, 1, 0))

    def test_hidden_text_mark_does_not_absorb_a_new_symbol(self):
        with connect(self.app.config['DB_PATH']) as db:
            db.execute("""INSERT INTO marks(id,file_id,page,x,y,category_id,source,source_key,created,updated)
                          VALUES('tm',?,0,.5,.5,'TEL-RJ45','pdf-text','t:1','now','now')""", (self.file,))
        match = dict(x=.5, y=.5, score=.98, angle=0, scale=1)
        sdai = self.open()
        with patch('bauen.app.search', return_value=Matches([match], {'layer': 'vector', 'seconds': 0})):
            found = sdai.post(f'/api/v1/files/{self.file}/auto-count-pdf', headers=H, json=dict(
                page=0, category_id='SDAI-003', template=dict(x=.48, y=.48, width=.04, height=.04)))
        self.assertEqual((found.json['found'], found.json['linked_to_text']), (1, 0), found.json)

    def test_label_rule_points_to_sdai_equipment(self):
        sdai = self.open()
        rules = f'/api/v1/projects/{self.project}/nomenclature-rules'
        self.assertEqual(sdai.get(rules).json, [])
        preview = f'/api/v1/files/{self.file}/symbol-text/preview'
        self.assertEqual(sdai.post(preview, headers=H, json=dict(page=0, pattern='TM#')).status_code, 400)
        self.assertEqual(sdai.post(rules, headers=H, json=dict(pattern='TM#', category_id='TEL-RJ45', family='RJ45')).status_code, 400)
        saved = sdai.post(rules, headers=H, json=dict(pattern='TM#', category_id='SDAI-003', family='SDAI'))
        self.assertEqual(saved.status_code, 201, saved.json)

        def read(source, page, active, region, color):
            labels = [dict(code_for('TM2', active), x=.3, y=.36, width_pt=12, height_pt=5, origin='pdf-text', confidence=100)]
            return labels, [dict(x=.3, y=.34, width_pt=8, height_pt=8, method='closed-outline')], [], {}, (600, 400)
        with patch('bauen.symbol_text.read_codes', side_effect=read):
            result = sdai.post(preview, headers=H, json=dict(page=0, pattern='TM#')).json
        self.assertEqual([(r['code'], r['positions'], r['points_rj45']) for r in result['by_code']], [('TM2', 1, 0)])
        applied = sdai.post(f'/api/v1/files/{self.file}/symbol-text/apply', headers=H, json=dict(preview_token=result['preview_token']))
        self.assertEqual(applied.json['found'], 1, applied.json)
        mark = sdai.get(f'/api/v1/files/{self.file}/marks').json[0]
        self.assertEqual((mark['category_id'], mark['status'], mark['source']), ('SDAI-003', 'pending', 'pdf-text'))
        # Trocar o equipamento de uma etiqueta guarda a associação anterior no histórico.
        sdai.post(rules, headers=H, json=dict(pattern='TM#', category_id='SDAI-004', family='SDAI'))
        event = next(e for e in sdai.get(f'/api/v1/projects/{self.project}/audit').json if e['action'] == 'nomenclature.rule')
        self.assertIn('SDAI-003', event['before_json'])


if __name__ == '__main__':
    unittest.main()
