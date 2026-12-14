import io
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import fitz
from bauen.app import create_app
from bauen.signature import Matches
from bauen.tasks import progress

H = {'X-Bauen-Client': '1'}


class TaskTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.app = create_app(Path(self.temp.name) / 'data')
        self.client = self.app.test_client()
        self.project = self.client.post('/api/v1/projects', json={'name': 'Tarefas'}, headers=H).json['id']
        with fitz.open() as doc:
            doc.new_page(width=400, height=300).draw_circle((80, 80), 5)
            pdf = doc.tobytes()
        self.file = self.client.post('/api/v1/projects/' + self.project + '/files',
            data={'file': (io.BytesIO(pdf), 'teste.pdf')}, headers=H).json['id']
        self.started = threading.Event()
        self.release = threading.Event()

    def tearDown(self):
        self.release.set()
        self.temp.cleanup()

    def slow_match(self, *args, **kwargs):
        self.started.set()
        if not self.release.wait(5):
            raise RuntimeError('Test did not release engine')
        progress(75, 'Comparação concluída')
        return Matches([], {'layer': 'vector', 'vector': 0, 'raster': 0, 'seconds': 0, 'warnings': []})

    def submit(self, **body):
        return self.client.post('/api/v1/tasks', json={
            'path': f'/files/{self.file}/auto-count-pdf',
            'body': {'page': 0, 'category_id': 'SDAI-001',
                     'template': {'x': .1, 'y': .1, 'width': .04, 'height': .04},
                     'save_template': True, **body}}, headers=H)

    def done(self, id):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            job = self.client.get('/api/v1/tasks/' + id).json
            if job['status'] not in ('queued', 'running'):
                return job
            time.sleep(.01)
        self.fail('Job did not finish')

    def test_zoom_and_reads_finish_while_engine_is_blocked(self):
        with patch('bauen.app.search', side_effect=self.slow_match):
            job = self.submit()
            self.assertEqual(202, job.status_code)
            id = job.json['id']
            self.assertTrue(self.started.wait(3))
            # This request cannot succeed if the engine still owns the gate.
            start = time.monotonic()
            detail = self.client.get(f'/api/v1/files/{self.file}/pages/0/detail?x=.1&y=.1&width=.2&height=.2&scale=2')
            self.assertEqual(200, detail.status_code, detail.json)
            self.assertLess(time.monotonic() - start, 1)
            self.assertEqual(200, self.client.get(f'/api/v1/files/{self.file}/marks').status_code)
            self.release.set()
            result = self.done(id)
            self.assertEqual('completed', result['status'], result)
            self.assertEqual(100, result['progress'])
            self.assertEqual(1, len(self.client.get(f'/api/v1/projects/{self.project}/templates').json))

    def test_edit_during_search_is_kept_and_the_search_completes(self):
        with patch('bauen.app.search', side_effect=self.slow_match):
            id = self.submit().json['id']
            self.assertTrue(self.started.wait(3))
            created = self.client.post(f'/api/v1/files/{self.file}/marks', headers=H,
                json={'page': 0, 'x': .6, 'y': .6, 'category_id': 'SDAI-001'})
            self.assertEqual(201, created.status_code)
            self.release.set()
            result = self.done(id)
            self.assertEqual('completed', result['status'], result)
            marks = self.client.get(f'/api/v1/files/{self.file}/marks').json
            self.assertEqual([created.json['id']], [m['id'] for m in marks])
            self.assertEqual(1, len(self.client.get(f'/api/v1/projects/{self.project}/templates').json))

    def test_running_cancellation_writes_nothing(self):
        with patch('bauen.app.search', side_effect=self.slow_match):
            id = self.submit().json['id']
            self.assertTrue(self.started.wait(3))
            self.assertEqual(200, self.client.delete('/api/v1/tasks/' + id, headers=H).status_code)
            self.release.set()
            self.assertEqual('cancelled', self.done(id)['status'])
            self.assertEqual([], self.client.get(f'/api/v1/projects/{self.project}/templates').json)

    def test_queue_is_bounded_and_queued_cancellation_is_immediate(self):
        with patch('bauen.app.search', side_effect=self.slow_match):
            first = self.submit().json['id']
            self.assertTrue(self.started.wait(3))
            queued = [self.submit().json['id'] for _ in range(3)]
            self.assertEqual(429, self.submit().status_code)
            for id in queued:
                self.assertEqual('cancelled', self.client.delete('/api/v1/tasks/' + id, headers=H).json['status'])
            self.release.set()
            self.assertEqual('completed', self.done(first)['status'])

    def test_original_changed_during_calculation_is_not_applied(self):
        with patch('bauen.app.search', side_effect=self.slow_match):
            id = self.submit().json['id']
            self.assertTrue(self.started.wait(3))
            original = Path(self.app.config['DATA_DIR'])/'files'/self.file/'original.pdf'
            original.write_bytes(original.read_bytes()+b'\n% changed externally')
            self.release.set()
            result = self.done(id)
            self.assertEqual('failed', result['status'], result)
            self.assertEqual(409, result['http_status'])
            self.assertEqual([], self.client.get(f'/api/v1/projects/{self.project}/templates').json)

    def test_sync_search_wait_does_not_hold_the_data_gate(self):
        with patch('bauen.app.search', side_effect=self.slow_match):
            id = self.submit().json['id']
            self.assertTrue(self.started.wait(3))
            replies=[]
            def sync_search():
                with self.app.test_client() as client:
                    replies.append(client.post(f'/api/v1/files/{self.file}/auto-count-pdf', headers=H,
                        json={'page':0,'category_id':'SDAI-001',
                              'template':{'x':.1,'y':.1,'width':.04,'height':.04}}))
            thread=threading.Thread(target=sync_search);thread.start()
            try:
                self.assertEqual(200,self.client.get(f'/api/v1/files/{self.file}/marks').status_code)
            finally:
                self.release.set();thread.join(5)
            self.assertFalse(thread.is_alive())
            self.assertEqual(200,replies[0].status_code)
            self.assertEqual('completed',self.done(id)['status'])

    def test_only_analysis_endpoints_and_client_header_are_accepted(self):
        self.assertEqual(403, self.client.post('/api/v1/tasks', json={}).status_code)
        for path in ['/projects', '/backups', '/files/x/symbol-text/apply', '//evil.test/x']:
            r = self.client.post('/api/v1/tasks', json={'path': path, 'body': {}}, headers=H)
            self.assertEqual(400, r.status_code)


if __name__ == '__main__':
    unittest.main()
