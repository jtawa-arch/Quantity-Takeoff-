"""Regression of the real HSBC sample through the job API; no browser required."""
import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from bauen.app import create_app
from bauen import __version__

source = ROOT / 'benchmarks/hsbc/original.pdf'
output = Path(sys.argv[1]) if len(sys.argv) > 1 else None
if output and output.exists():
    raise SystemExit('Refusing to overwrite an existing report')
H = {'X-Bauen-Client': '1'}
with tempfile.TemporaryDirectory() as td:
    app = create_app(Path(td) / 'data', disciplines=('SDAI', 'TELECOM'))
    c = app.test_client()
    project = c.post('/api/v1/projects', headers=H, json={'name': 'HSBC v0.13 regression'}).json['id']
    with source.open('rb') as stream:
        r = c.post(f'/api/v1/projects/{project}/files', data={'file': (stream, source.name)}, headers=H)
    assert r.status_code == 201, r.json
    file = r.json['id']
    job = c.post('/api/v1/tasks', headers=H, json={
        'path': f'/files/{file}/symbol-text/preview', 'body': {'page': 0, 'color': 'magenta'}})
    assert job.status_code == 202, job.json
    id = job.json['id']
    start = time.monotonic()
    detail_time = None
    stages = []
    deadline = time.monotonic() + 300
    while time.monotonic() < deadline:
        status = c.get('/api/v1/tasks/' + id).json
        if not stages or stages[-1]['stage'] != status['stage']:
            stages.append({k: status[k] for k in ('status', 'progress', 'stage')})
            print(stages[-1], flush=True)
        if status['status'] == 'running' and status['progress'] >= 8 and detail_time is None:
            detail_start = time.monotonic()
            detail = c.get(f'/api/v1/files/{file}/pages/0/detail?x=.1&y=.2&width=.1&height=.1&scale=2')
            assert detail.status_code == 200, detail.json
            detail_time = time.monotonic() - detail_start
            assert detail.data.startswith(b'\x89PNG')
            print('Detail loaded while OCR was running:', round(detail_time, 3), 'seconds', flush=True)
        if status['status'] not in ('queued', 'running'):
            break
        time.sleep(.25)
    assert status['status'] == 'completed', status
    preview = status['result']
    assert c.get(f'/api/v1/files/{file}/marks').json == []
    baseline = json.loads((ROOT / 'benchmarks/hsbc/resultado_v0.12.1.json').read_text())
    assert preview['counts'] == baseline['counts'], (preview['counts'], baseline['counts'])
    assert preview['by_code'] == baseline['by_code']
    result = c.post(f'/api/v1/files/{file}/symbol-text/apply', headers=H,
                    json={'preview_token': preview['preview_token'], 'include_text_only': True})
    assert result.status_code == 200, result.json
    exported = c.get(f'/api/v1/projects/{project}/export.json').json
    assert exported['application_version'] == __version__
    assert exported['telecom_nomenclature']['confirmed_points_rj45'] == 0
    for row in exported['telecom_by_code']:
        expected=[r for r in baseline['labels'] if r['code']==row['code'] and r['outcome']!='ambiguous']
        assert row['pending_positions']==len(expected)
        assert row['pending_points_rj45']==sum(r['points_rj45'] for r in expected)
    marks = c.get(f'/api/v1/files/{file}/marks').json
    assert len(marks) == 91 and all(m['status'] == 'pending' for m in marks)
    assert detail_time is not None
    report = dict(version=__version__,source_sha256=exported['files'][0]['sha256'],
                  elapsed_seconds=round(time.monotonic()-start, 3),
                  detail_during_ocr_seconds=round(detail_time, 3),stages=stages,
                  counts=preview['counts'],by_code=preview['by_code'],
                  stored_pending_positions=len(marks),telecom_by_code=exported['telecom_by_code'],
                  comparison='Same candidates as v0.12.1; this is regression, not accuracy/recall measurement',
                  validation_surface='Flask API / background task; browser not executed')
    if output:
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
