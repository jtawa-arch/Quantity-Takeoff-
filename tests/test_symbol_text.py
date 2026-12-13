"""Family preview/apply, independent evidence, review state and stale protection."""
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import fitz
from openpyxl import load_workbook
from bauen.app import create_app
from bauen.symbol_text import associate
from bauen.text_validation import code_for,default_rules

H={'X-Bauen-Client':'1'}

class SymbolTextTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.app=create_app(Path(self.tmp.name)/'data',disciplines=('SDAI','TELECOM','CFTV'));self.app.testing=True;self.c=self.app.test_client()
        self.project=self.c.post('/api/v1/projects',headers=H,json={'name':'TM família'}).json['id']
        with fitz.open() as d:
            p=d.new_page(width=600,height=400);p.insert_text((120,110),'TM1');raw=d.tobytes()
        self.file=self.c.post(f'/api/v1/projects/{self.project}/files',headers=H,data={'file':(io.BytesIO(raw),'tm.pdf')}).json['id']
        self.labels=[]
        for code,x,y in [('TM1',.2,.26),('TM2',.5,.46),('TM3',.8,.66)]:
            self.labels.append(dict(code_for(code,default_rules()),x=x,y=y,width_pt=12,height_pt=5,origin='local-code-ocr',confidence=99))
        self.symbols=[dict(x=.2,y=.24,width_pt=8,height_pt=8,method='closed-outline'),dict(x=.5,y=.44,width_pt=8,height_pt=8,method='closed-outline')]
        self.mock=patch('bauen.symbol_text.read_codes',side_effect=lambda *a,**kw:(self.labels,self.symbols,[],{},(600,400)));self.mock.start()
    def tearDown(self):self.mock.stop();self.tmp.cleanup()
    def preview(self,**kw):return self.c.post(f'/api/v1/files/{self.file}/symbol-text/preview',headers=H,json={"page":0,**kw})
    def apply(self,p,**kw):return self.c.post(f'/api/v1/files/{self.file}/symbol-text/apply',headers=H,json=dict(preview_token=p['preview_token'],**kw))
    def marks(self):return self.c.get(f'/api/v1/files/{self.file}/marks').json
    def test_preview_family_and_apply_do_not_multiply_positions(self):
        p=self.preview();self.assertEqual(p.status_code,200,p.json)
        self.assertEqual(self.marks(),[])
        self.assertEqual((p.json['counts']['matched'],p.json['counts']['text_only']),(2,1))
        self.assertEqual([r['code'] for r in p.json['by_code']],['TM1','TM2','TM3'])
        applied=self.apply(p.json);self.assertEqual(applied.status_code,200,applied.json)
        self.assertEqual(applied.json['found'],3);self.assertTrue(all(m['status']=='pending' for m in self.marks()))
        out=self.c.get(f'/api/v1/projects/{self.project}/export.json').json
        self.assertEqual(out['telecom_nomenclature']['pending_positions'],3)
        self.assertEqual(out['telecom_nomenclature']['pending_points_rj45'],6)
        self.assertEqual([(r['code'],r['pending_positions'],r['pending_points_rj45']) for r in out['telecom_by_code']],[('TM1',1,1),('TM2',1,2),('TM3',1,3)])
        wb=load_workbook(io.BytesIO(self.c.get(f'/api/v1/projects/{self.project}/export.xlsx').data));self.assertIn('Pontos RJ45',wb.sheetnames)
        self.assertEqual(self.apply(self.preview().json).json['found'],0)
        self.assertEqual(len(self.marks()),3)
    def test_rejected_and_reviewed_incompatible_marks_are_preserved(self):
        rejected=self.c.post(f'/api/v1/files/{self.file}/marks',headers=H,json=dict(page=0,x=.2,y=.24,category_id='TEL-RJ45',status='pending')).json
        self.c.patch('/api/v1/marks',headers=H,json=dict(changes=[dict(id=rejected['id'],version=rejected['version'])],updates=dict(status='rejected')))
        reviewed=self.c.post(f'/api/v1/files/{self.file}/marks',headers=H,json=dict(page=0,x=.5,y=.44,category_id='CFTV-001',status='confirmed')).json
        applied=self.apply(self.preview().json);self.assertEqual(applied.json['found'],1);self.assertEqual(applied.json['preserved'],2)
        rows={m['id']:m for m in self.marks()};self.assertEqual(rows[rejected['id']]['status'],'rejected');self.assertEqual(rows[reviewed['id']]['category_id'],'CFTV-001')
    def test_stale_preview_cannot_apply_after_change(self):
        p=self.preview().json
        self.c.post(f'/api/v1/files/{self.file}/marks',headers=H,json=dict(page=0,x=.1,y=.1,category_id='TEL-RJ45'))
        self.assertEqual(self.apply(p).status_code,409);self.assertEqual(len(self.marks()),1)
        self.assertEqual(self.apply(dict(preview_token='made-up')).status_code,409)
    def test_symbols_and_labels_respect_exclusion_zones(self):
        body=dict(page=0,name='Legenda',box=dict(x=.45,y=.40,width=.1,height=.1))
        p=self.c.post(f'/api/v1/files/{self.file}/zones/preview',headers=H,json=body).json
        self.c.post(f'/api/v1/files/{self.file}/zones',headers=H,json=dict(body,preview_token=p['preview_token']))
        p=self.preview();self.assertEqual(p.json['excluded_zones'],1)
        self.assertEqual([v['code'] for v in p.json['labels']],['TM1','TM3'])
    def test_text_only_can_be_omitted_and_ambiguous_associations_are_explicit(self):
        self.symbols.append(dict(self.symbols[0],x=.203))
        p=self.preview().json;self.assertEqual(p['counts']['ambiguous'],1)
        result=self.apply(p,include_text_only=False);self.assertEqual(result.json['found'],1)
        self.assertEqual(self.marks()[0]['attrs']['nomenclature_validation']['code'],'TM2')
    def test_changed_original_and_invalid_parameters_fail_without_writes(self):
        self.assertEqual(self.preview(color='unknown').status_code,400)
        self.assertEqual(self.preview(page=True).status_code,400)
        p=self.preview().json
        folder=self.app.config['DATA_DIR']/'files'/self.file
        (folder/'original.pdf').write_bytes(b'changed')
        self.assertEqual(self.apply(p).status_code,409);self.assertEqual(self.marks(),[])

if __name__=='__main__':unittest.main()
