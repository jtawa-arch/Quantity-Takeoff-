import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bauen.app import create_app
from bauen.reference_corpus import REFERENCE_ROOT, sheets, source_for, preview_for


H = {'X-Bauen-Client': '1'}


@unittest.skipUnless((REFERENCE_ROOT/'manifesto.json').is_file(), 'Acervo opcional não instalado')
class ReferenceCorpusTests(unittest.TestCase):
    def test_all_files_and_previews_are_traceable(self):
        items = sheets()
        self.assertEqual(32, len(items))
        self.assertEqual({'GAB', 'NCN007', 'RAM-HSBC1', 'REB', '1181', 'ICDA 26-012'}, {s['project'] for s in items})
        self.assertEqual(len({s['id'] for s in items}), 32)
        for sheet in items:
            path = source_for(sheet)
            self.assertTrue(path.is_file(), sheet['id'])
            self.assertTrue(preview_for(sheet).is_file(), sheet['id'])
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), sheet['sha256'])
            self.assertGreater(sheet['vector_paths_first_page'], 20)
            self.assertFalse(sheet['training_labels'])
            self.assertFalse(sheet['validated_quantities'])

    def test_api_lists_and_imports_without_approving_counts(self):
        with tempfile.TemporaryDirectory() as td:
            app = create_app(Path(td) / 'data')
            app.testing = True
            client = app.test_client()
            project = client.post('/api/v1/projects', headers=H, json={'name': 'Referências'}).json['id']
            items = client.get('/api/v1/reference-sheets').json
            self.assertEqual(32, len(items))
            sheet = items[0]
            response = client.get('/api/v1/reference-sheets/' + sheet['id'] + '/preview')
            self.assertEqual(200, response.status_code)
            self.assertEqual('image/jpeg', response.mimetype)
            response.close()
            mock_meta = ({'pages': [{'index': 0, 'name': 'Página 1'}], 'layers': [], 'warnings': []}, [])
            with patch('bauen.app.pdf_import', return_value=mock_meta) as importer:
                response = client.post('/api/v1/projects/' + project + '/reference-sheets/' + sheet['id'] + '/import', headers=H)
                self.assertEqual(201, response.status_code, response.json)
                self.assertEqual(1, importer.call_count)
            records = client.get('/api/v1/projects/' + project + '/files').json
            self.assertEqual(1, len(records))
            self.assertEqual(sheet['sha256'], records[0]['sha256'])
            self.assertEqual(sheet['id'], records[0]['metadata']['reference_origin']['sheet_id'])
            self.assertEqual(0, records[0]['metadata']['reference_origin']['validated_quantities'])
            self.assertEqual(409, client.post('/api/v1/projects/' + project + '/reference-sheets/' + sheet['id'] + '/import', headers=H).status_code)
            self.assertEqual(403, client.post('/api/v1/projects/' + project + '/reference-sheets/' + sheet['id'] + '/import').status_code)
            self.assertEqual(404, client.post('/api/v1/projects/' + project + '/reference-sheets/../../etc/passwd/import', headers=H).status_code)

    def test_full_pdf_import_from_bundled_acervo(self):
        with tempfile.TemporaryDirectory() as td:
            app = create_app(Path(td) / 'data')
            app.testing = True
            client = app.test_client()
            project = client.post('/api/v1/projects', headers=H, json={'name': 'Diagrama'}).json['id']
            slug = 'RAM-HSBC1-SEG-A-701-00A-PB-R00'
            response = client.post('/api/v1/projects/' + project + '/reference-sheets/' + slug + '/import', headers=H)
            self.assertEqual(201, response.status_code, response.json)
            imported = client.get('/api/v1/projects/' + project + '/files').json[0]
            self.assertEqual('vetorial', imported['metadata']['pages'][0]['content_mode'])
            self.assertGreater(imported['metadata']['pages'][0]['vector_paths'], 100)
            self.assertEqual([], client.get('/api/v1/files/' + response.json['id'] + '/marks').json)


if __name__ == '__main__':
    unittest.main()
