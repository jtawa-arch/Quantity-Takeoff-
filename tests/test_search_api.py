"""Busca pela API: tudo Pendente com pontuação, configurações do projeto, parciais e blocos do DXF."""
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import time
import unittest
from unittest.mock import patch

import ezdxf
import fitz

from bauen import cad_search
from bauen.app import create_app
from bauen.signature import Matches

H = {'X-Bauen-Client': '1'}
# Ajustes de um projeto novo: o Inspetor e o Leitor de legenda usam a IA do servidor (grátis); o resto, regras.
SETTINGS = dict(sensitivity=.86, threshold=.90, contador='regras', validador='servidor', confirmador='regras', leitor='servidor', agente_segundos=120, agente_usd=1)
SAMPLE = dict(x=48/400, y=48/300, width=24/400, height=34/300)


class Case(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.app = create_app(self.root/'data')
        self.client = self.app.test_client()
        self.project = self.post('/projects', dict(name='Busca')).json['id']

    def tearDown(self):
        self.temp.cleanup()

    def get(self, path):
        return self.client.get('/api/v1'+path)

    def post(self, path, body):
        return self.client.post('/api/v1'+path, json=body, headers=H)

    def patch(self, path, body):
        return self.client.patch('/api/v1'+path, json=body, headers=H)

    def upload(self, name, content):
        reply = self.client.post(f'/api/v1/projects/{self.project}/files', data={'file': (io.BytesIO(content), name)}, headers=H)
        self.assertEqual(reply.status_code, 201, reply.json)
        return reply.json['id']

    def marks(self, file):
        return self.get(f'/files/{file}/marks').json


def detector(page, x, y, label=None):
    page.draw_circle((x, y), 9, color=(1, 0, 0), width=3)
    page.draw_line((x, y+9), (x, y+19), color=(1, 0, 0), width=3)
    if label:
        page.insert_text((x+14, y+4), label, fontsize=9)


class PdfTests(Case):
    def setUp(self):
        super().setUp()
        with fitz.open() as doc:
            page = doc.new_page(width=400, height=300)
            for x, y, label in ((60, 60, 'DF1'), (160, 60, 'DF2'), (260, 60, 'AM1'), (60, 180, None)):
                detector(page, x, y, label)
            self.file = self.upload('planta.pdf', doc.tobytes())

    def search(self, **body):
        reply = self.post(f'/files/{self.file}/auto-count-pdf', dict(page=0, category_id='SDAI-001', template=SAMPLE, **body))
        self.assertEqual(reply.status_code, 200, reply.json)
        return reply.json

    def test_results_are_pending_with_score_and_survive_a_new_search(self):
        first = self.search()
        self.assertEqual((first['found'], first['pending'], first['method']), (4, 4, 'assinatura vetorial'))
        marks = self.marks(self.file)
        self.assertTrue(all(m['status'] == 'pending' and m['attrs']['score'] >= .86 and m['attrs']['engine'] == 'signature-v1' for m in marks))
        kept, gone = marks[0], marks[1]
        self.patch('/marks', dict(changes=[dict(id=kept['id'], version=kept['version'])], updates=dict(status='confirmed')))
        self.patch('/marks', dict(changes=[dict(id=gone['id'], version=gone['version'])], updates=dict(status='rejected')))
        again = self.search()
        self.assertEqual((again['found'], again['existing_retained'], again['excluded_preserved']), (0, 4, 1))
        self.assertTrue(again['diagnostics']['cached'])
        after = {m['id']: m['status'] for m in self.marks(self.file)}
        self.assertEqual((len(after), after[kept['id']], after[gone['id']]), (4, 'confirmed', 'rejected'))

    def test_settings_belong_to_the_project_and_drive_the_search(self):
        url = f'/projects/{self.project}/settings'
        self.assertEqual(self.get(url).json, SETTINGS)
        for wrong in ({}, dict(sensitivity=.2), dict(sensitivity='0.9'), dict(threshold=True), dict(threshold=1.2), dict(other=1)):
            self.assertEqual(self.patch(url, wrong).status_code, 400, wrong)
        self.assertEqual(self.patch(url, dict(sensitivity=.93)).json, dict(SETTINGS, sensitivity=.93))
        self.assertEqual(self.patch(url, dict(threshold=.95)).json, dict(SETTINGS, sensitivity=.93, threshold=.95))
        other = self.post('/projects', dict(name='Outro')).json
        self.assertEqual(other['settings'], SETTINGS)
        listed = {p['id']: p['settings'] for p in self.get('/projects').json}
        self.assertEqual(listed[self.project], dict(SETTINGS, sensitivity=.93, threshold=.95))
        self.assertEqual(self.search()['min_score'], .93)
        self.assertEqual(self.search(min_score=.7)['min_score'], .7)
        self.assertIn('project.settings', [row['action'] for row in self.get(f'/projects/{self.project}/audit').json])
        self.assertEqual(self.get(f'/projects/{self.project}/export.json').json['project']['settings'], dict(SETTINGS, sensitivity=.93, threshold=.95))

    def test_symbol_and_text(self):
        for pattern, category in (('DF#', 'SDAI-001'), ('AM#', 'SDAI-003')):
            self.assertEqual(self.post(f'/projects/{self.project}/nomenclature-rules',
                                       dict(pattern=pattern, category_id=category, family='SDAI')).status_code, 201)
        result = self.search(with_text=True)
        self.assertEqual(result['diagnostics']['label'], dict(code='DF1', expected='DF#', matched=2, conflict=1, missing=1))
        checks = {(m['attrs'].get('nomenclature_validation') or {}).get('code'): m for m in self.marks(self.file)}
        self.assertEqual({k: (v['attrs'].get('nomenclature_validation') or {}).get('outcome') for k, v in checks.items()},
                         {'DF1': 'matched', 'DF2': 'matched', 'AM1': 'conflict', None: None})
        self.assertTrue(all(m['status'] == 'pending' for m in checks.values()))
        self.assertLess(checks['AM1']['attrs']['score'], checks[None]['attrs']['score'])
        self.assertEqual(self.post(f'/files/{self.file}/auto-count-pdf', dict(page=0, category_id='SDAI-001', template=SAMPLE, with_text='sim')).status_code, 400)

    def test_partial_results_travel_only_when_they_change(self):
        def slow(source, box, target, min_score, region=None, cache=None, publish=None):
            publish([dict(x=.1, y=.2, score=.91)])
            publish([dict(x=.1, y=.2, score=.91), dict(x=.3, y=.2, score=.95)])
            return Matches([], dict(layer='vector', seconds=0, warnings=[]))
        with patch('bauen.app.search', side_effect=slow):
            id = self.post('/tasks', dict(path=f'/files/{self.file}/auto-count-pdf', body=dict(page=0, category_id='SDAI-001', template=SAMPLE))).json['id']
            for _ in range(200):
                job = self.get(f'/tasks/{id}?after=0').json
                if job['status'] not in ('queued', 'running'):
                    break
                time.sleep(.02)
        self.assertEqual((job['status'], job['partial_version'], job['partial']), ('completed', 2, [[.1, .2, .91], [.3, .2, .95]]))
        self.assertNotIn('partial', self.get(f'/tasks/{id}?after=2').json)
        self.assertNotIn('partial', self.get(f'/tasks/{id}').json)

    def test_library_run_reports_models_that_cannot_be_compared(self):
        self.search(save_template=True)
        with fitz.open() as doc:
            page = doc.new_page(width=400, height=300)
            for x in (80, 200):
                detector(page, x, 150)
            target = self.upload('outra.pdf', doc.tobytes())
        self.post(f'/files/{self.file}/auto-count-pdf', dict(page=0, category_id='SDAI-002', template=dict(x=.1, y=.1, width=.1, height=.1), save_template=True))
        ids = [t['id'] for t in self.get(f'/projects/{self.project}/templates').json]
        with self.app.app_context(), sqlite3.connect(self.app.config['DB_PATH']) as db:      # Amostra num canto vazio da folha.
            db.execute('UPDATE symbol_templates SET x=.9,y=.9,width=.05,height=.05 WHERE category_id=?', ('SDAI-002',))
        db.close()
        result = self.post(f'/projects/{self.project}/templates/run', dict(file_id=target, page=0, template_ids=ids)).json
        self.assertEqual((result['found'], result['pending'], result['processed'], len(result['skipped'])), (2, 2, 1, 1), result)
        self.assertIn('vazia', result['skipped'][0]['reason'])
        self.assertTrue(all(m['status'] == 'pending' and m['attrs']['sample_template_id'] for m in self.marks(target)))


class DxfTests(Case):
    """No DXF a busca usa o nome e os atributos do bloco, sem comparar imagem."""

    def setUp(self):
        super().setUp()
        doc = ezdxf.new('R2018')
        space = doc.modelspace()
        space.add_lwpolyline([(0, 0), (400, 0), (400, 300), (0, 300)], close=True)
        for name in ('DETECTOR', 'DETECTOR_COPIA', 'OBRA$0$DETECTOR'):
            block = doc.blocks.new(name)
            block.add_circle((0, 0), 3)
            block.add_line((-2, 0), (2, 0))
            block.add_attdef('TIPO', (0, 4), height=2)
            block.add_attdef('TAG', (0, 7), height=2)
        siren = doc.blocks.new('SIRENE')
        siren.add_lwpolyline([(-3, -3), (3, -3), (0, 3)], close=True)
        siren.add_line((0, 0), (0, 2))
        rows = [('DETECTOR', 40, 40, 'FUMACA', 'DF-01'), ('DETECTOR', 120, 40, 'FUMACA', 'DF-02'), ('DETECTOR', 200, 40, 'TERMICO', 'DT-01'),
                ('DETECTOR_COPIA', 40, 120, 'FUMACA', 'DF-03'), ('OBRA$0$DETECTOR', 120, 120, 'FUMACA', 'DF-04')]
        for name, x, y, kind, tag in rows:
            space.add_blockref(name, (x, y)).add_auto_attribs(dict(TIPO=kind, TAG=tag))
        for x, text in ((40, 'AV1'), (120, 'AV2'), (200, None)):
            space.add_blockref('SIRENE', (x, 220))
            if text:
                space.add_text(text, height=3, dxfattribs=dict(insert=(x+5, 219)))
        path = self.root/'planta.dxf'
        doc.saveas(path)
        self.file = self.upload('planta.dxf', path.read_bytes())
        self.sample = next(m for m in self.marks(self.file) if m['attrs'].get('TAG') == 'DF-01')

    def run_search(self, blocks, category='SDAI-001', **options):
        sources = [s for s in self.get(f'/files/{self.file}/auto-sources').json if s['block'] in blocks]
        body = dict(category_id=category, sources=sources, **options)
        preview = self.post(f'/files/{self.file}/auto-count-cad/preview', body)
        self.assertEqual(preview.status_code, 200, preview.json)
        applied = self.post(f'/files/{self.file}/auto-count-cad', dict(body, preview_token=preview.json['preview_token']))
        self.assertEqual(applied.status_code, 200, applied.json)
        return preview.json, applied.json

    def test_blocks_are_listed_by_likeness(self):
        self.assertNotIn('score', self.get(f'/files/{self.file}/auto-sources').json[0])
        found = {s['block']: (s['name'], s['score']) for s in self.get(f'/files/{self.file}/auto-sources?like={self.sample["id"]}').json}
        self.assertEqual(found, {'DETECTOR': ('DETECTOR', 1), 'OBRA$0$DETECTOR': ('DETECTOR', 1),
                                 'DETECTOR_COPIA': ('DETECTOR_COPIA', cad_search.RENAMED), 'SIRENE': ('SIRENE', 0)})
        self.assertEqual(self.get(f'/files/{self.file}/auto-sources?like=nada').status_code, 400)

    def test_name_and_attributes_give_the_score(self):
        blocks = ('DETECTOR', 'OBRA$0$DETECTOR', 'DETECTOR_COPIA')
        preview, applied = self.run_search(blocks, sample=self.sample['id'])
        self.assertEqual((preview['counts']['will_update'], preview['counts']['below'], applied['pending']), (5, 0, 5))
        score = {m['attrs']['TAG']: m['attrs']['score'] for m in self.marks(self.file) if m['category_id']}
        self.assertEqual((score['DF-01'], score['DF-02'], score['DF-04'], score['DF-03']), (1, 1, 1, cad_search.RENAMED))
        self.assertLess(score['DT-01'], score['DF-03'])       # Mesmo bloco, outro tipo no atributo.
        self.assertTrue(all(m['status'] == 'pending' for m in self.marks(self.file)))
        preview, _ = self.run_search(blocks, 'SDAI-002', sample=self.sample['id'], min_score=.95)
        self.assertEqual((preview['counts']['below'], preview['counts']['reclassified']), (2, 3))

    def test_symbol_and_text_from_attribute_or_nearby_text(self):
        for pattern, category in (('DF-#', 'SDAI-001'), ('DT-#', 'SDAI-002'), ('AV#', 'SDAI-004')):
            self.assertEqual(self.post(f'/projects/{self.project}/nomenclature-rules',
                                       dict(pattern=pattern, category_id=category, family='SDAI')).status_code, 201)
        self.run_search(('DETECTOR',), sample=self.sample['id'], with_text=True)
        checks = {m['attrs']['TAG']: m['attrs']['nomenclature_validation'] for m in self.marks(self.file) if m['category_id'] == 'SDAI-001'}
        self.assertEqual({k: v['outcome'] for k, v in checks.items()}, {'DF-01': 'matched', 'DF-02': 'matched', 'DT-01': 'conflict'})
        self.assertEqual((checks['DT-01']['source'], checks['DT-01']['category_from_text']), ('cad-attribute', 'SDAI-002'))
        self.run_search(('SIRENE',), 'SDAI-004', with_text=True)
        sirens = [m['attrs'].get('nomenclature_validation', {}).get('code') for m in self.marks(self.file) if m['category_id'] == 'SDAI-004']
        self.assertEqual(sorted(sirens, key=str), ['AV1', 'AV2', None])

    def test_drawing_is_read_once(self):
        """A leitura feita na importação serve a todas as buscas, inclusive depois de reabrir o programa."""
        (cache,) = (self.root/'data'/'cache'/'cad').glob('*.json')
        with patch('bauen.cad_search.read', side_effect=AssertionError('não deveria reler o arquivo')):
            self.run_search(('DETECTOR',))
            cad_search._memory.clear()
            self.assertEqual(len(self.get(f'/files/{self.file}/auto-sources').json), 4)
        cache.write_text('{', encoding='utf-8')               # Cache estragado: o DXF é lido outra vez.
        cad_search._memory.clear()
        self.assertEqual(len(self.get(f'/files/{self.file}/auto-sources').json), 4)
        self.assertIn('blocks', json.loads(cache.read_text(encoding='utf-8')))

    def test_search_never_loses_a_decision(self):
        rows = [m for m in self.marks(self.file) if m['block'] == 'DETECTOR']
        self.patch('/marks', dict(changes=[dict(id=rows[0]['id'], version=1)], updates=dict(status='confirmed', category_id='SDAI-001')))
        self.patch('/marks', dict(changes=[dict(id=rows[1]['id'], version=1)], updates=dict(status='rejected')))
        preview, applied = self.run_search(('DETECTOR',))
        self.assertEqual((preview['counts']['already_confirmed'], preview['counts']['rejected'], applied['pending']), (1, 1, 1))
        after = {m['id']: m['status'] for m in self.marks(self.file)}
        self.assertEqual([after[m['id']] for m in rows], ['confirmed', 'rejected', 'pending'])
        history = self.get(f'/projects/{self.project}/audit').json
        change = next(r for r in history if r['action'] == 'mark.update')
        self.assertEqual(json.loads(json.loads(change['before_json'])['attrs']).get('score'), None)


if __name__ == '__main__':
    unittest.main()
