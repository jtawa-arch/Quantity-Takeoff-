"""Segunda etapa: compatibilidade, prevenção de duplicados e API opt-in."""
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import fitz
from openpyxl import load_workbook

from bauen.app import create_app
from bauen import __version__
from bauen.text_validation import code_for, default_rules, deduplicate_labels, reconcile

H = {'X-Bauen-Client':'1'}
FULL = {'x':0,'y':0,'width':1,'height':1}


class RecognitionTest(unittest.TestCase):
    def test_whole_codes_and_future_extensions(self):
        rules=default_rules()
        self.assertEqual(code_for('TM2',rules)['points_rj45'],2)
        self.assertEqual(code_for('tm1',rules)['category_id'],'TEL-RJ45')
        self.assertIsNone(code_for('TM23',rules))
        self.assertIsNone(code_for('TM2A',rules))
        self.assertIsNone(code_for('AP',rules))
        self.assertIsNone(code_for('W',rules))
        enabled=[dict(r,active=True) for r in rules]
        self.assertEqual(code_for('W',enabled)['family'],'WIFI')
        rules.append(dict(pattern='AP',family='WIFI',category_id='TEL-007',
                          compatible_categories=['TEL-007'],port_mode='fixed',port_value=0))
        self.assertEqual(code_for('AP',rules)['category_id'],'TEL-007')

    def test_nearest_only_ambiguity_conflict_and_cross_category(self):
        label={**code_for('TM2',default_rules()),'x':.20,'y':.25,'origin':'pdf-text','confidence':100}
        a={'id':'sym','x':.20,'y':.25,'category_id':'TEL-002','status':'pending','source':'pdf-auto'}
        result=reconcile([label],[a],600,400)
        self.assertEqual(result[0]['outcome'],'matched')
        a['category_id']='CFTV-001'
        self.assertEqual(reconcile([label],[a],600,400)[0]['outcome'],'conflict')
        self.assertEqual(reconcile([label],[],600,400)[0]['outcome'],'text_only')
        b={**a,'id':'sym2','x':.21}
        self.assertEqual(reconcile([label],[a,b],600,400)[0]['outcome'],'ambiguous')
        second=dict(label,code='TM1',x=.201)
        self.assertEqual([v['outcome'] for v in reconcile([label,second],[a],600,400)],['ambiguous','ambiguous'])
        old={'id':'text','source':'pdf-text','status':'rejected','x':.20,'y':.25}
        self.assertEqual(reconcile([label],[old],600,400)[0]['outcome'],'existing_text')
        duplicates=deduplicate_labels([label,dict(label,origin='ocr-magenta',confidence=85)],600,400)
        self.assertEqual(len(duplicates),1)


class IntegrationTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        # As regras de telecom continuam no modelo, mesmo fora da tela nesta fase.
        self.app=create_app(self.root/'data',disciplines=('SDAI','TELECOM','CFTV'))
        self.app.testing=True
        self.client=self.app.test_client()
        self.project=self.client.post('/api/v1/projects',json={'name':'Levantamento TEL'},headers=H).json['id']
        pdf=self.root/'tm.pdf'
        doc=fitz.open();page=doc.new_page(width=600,height=400)
        page.insert_text((120,110),'TM2',fontsize=12,color=(.8,0,.8))
        page.insert_text((300,180),'TM1',fontsize=12,color=(.8,0,.8))
        page.insert_text((540,210),'TM8',fontsize=12,color=(.8,0,.8))  # Legenda excluída
        doc.save(pdf);doc.close()
        with pdf.open('rb') as stream:
            resp=self.client.post(f'/api/v1/projects/{self.project}/files',
                data={'file':(stream,'tm.pdf')},headers=H)
        self.assertEqual(resp.status_code,201,resp.json)
        self.file=resp.json['id']

    def tearDown(self):self.temp.cleanup()

    def run_validation(self,**options):
        req={'page':0,'ocr':'off',**options}
        return self.client.post(f'/api/v1/files/{self.file}/validate-nomenclature',json=req,headers=H)

    def test_opt_in_text_pendency_audit_and_idempotency(self):
        home=self.client.get('/')
        self.assertEqual(home.status_code,200)
        self.assertIn(b'id="textBtn"',home.data)
        self.assertIn(('v'+__version__).encode(),home.data)
        home.close()
        rules=self.client.get(f'/api/v1/projects/{self.project}/nomenclature-rules').json
        self.assertEqual([r['pattern'] for r in rules],['TM#','W'])
        preview=self.run_validation()
        self.assertEqual(preview.status_code,200,preview.json)
        self.assertEqual(preview.json['counts']['text_only'],2)
        self.assertEqual(self.client.get(f'/api/v1/files/{self.file}/marks').json,[])
        applied=self.run_validation(apply=True)
        self.assertEqual(applied.status_code,200,applied.json)
        self.assertEqual(applied.json['applied']['text_pending'],2)
        marks=self.client.get(f'/api/v1/files/{self.file}/marks').json
        self.assertEqual(len(marks),2)
        self.assertTrue(all(m['source']=='pdf-text' and m['status']=='pending' for m in marks))
        self.assertEqual(sorted(m['attrs']['points_rj45'] for m in marks),[1,2])
        self.assertEqual(self.run_validation(apply=True).json['applied']['text_pending'],0)
        self.assertEqual(self.client.get(f'/api/v1/projects/{self.project}/summary').json[0]['confirmed'],0)
        exported=self.client.get(f'/api/v1/projects/{self.project}/export.json').json
        self.assertEqual(exported['telecom_nomenclature']['pending_points_rj45'],3)
        self.assertEqual(exported['telecom_nomenclature']['confirmed_points_rj45'],0)
        workbook=load_workbook(io.BytesIO(self.client.get(
            f'/api/v1/projects/{self.project}/export.xlsx').data))
        self.assertIn('Pontos RJ45',workbook.sheetnames)

    def test_symbol_reconciliation_then_conflict(self):
        mark=self.client.post(f'/api/v1/files/{self.file}/marks',
           json={'page':0,'x':.218,'y':.266,'category_id':'TEL-002'},headers=H)
        self.assertEqual(mark.status_code,201,mark.json)
        matched=self.run_validation(apply=True,region=FULL)
        self.assertEqual(matched.json['counts']['matched'],1,matched.json)
        self.assertEqual(matched.json['applied']['annotated'],1)
        rows=self.client.get(f'/api/v1/files/{self.file}/marks').json
        resolved=next(m for m in rows if m['id']==mark.json['id'])
        self.assertEqual(resolved['attrs']['nomenclature_validation']['points_rj45'],2)
        # Outra categoria no mesmo ponto provoca revisão (nunca confirmação).
        changed=self.client.patch('/api/v1/marks',json={'changes':[{'id':resolved['id'],'version':resolved['version']}],
            'updates':{'category_id':'CFTV-001','status':'confirmed'}},headers=H)
        self.assertEqual(changed.status_code,200,changed.json)
        conflict=self.run_validation(apply=True,region=FULL)
        self.assertEqual(conflict.json['counts']['conflict'],1)
        changed=self.client.get(f'/api/v1/files/{self.file}/marks').json
        restored=next(m for m in changed if m['id']==resolved['id'])
        self.assertEqual(restored['status'],'pending')
        self.assertEqual(restored['category_id'],'CFTV-001')

    def test_rule_registry_is_scoped(self):
        result=self.client.post(f'/api/v1/projects/{self.project}/nomenclature-rules',
            json={'pattern':'AP','category_id':'TEL-007','family':'WIFI',
                  'port_mode':'fixed','port_value':0},headers=H)
        self.assertEqual(result.status_code,201,result.json)
        own=self.client.get(f'/api/v1/projects/{self.project}/nomenclature-rules').json
        self.assertIn('AP',[r['pattern'] for r in own])
        other=self.client.post('/api/v1/projects',json={'name':'Outro'},headers=H).json['id']
        other_rules=self.client.get(f'/api/v1/projects/{other}/nomenclature-rules').json
        self.assertNotIn('AP',[r['pattern'] for r in other_rules])
        invalid=self.client.post(f'/api/v1/projects/{self.project}/nomenclature-rules',
            json={'pattern':'(.*)','category_id':'TEL-007','family':'WIFI','port_mode':'fixed'},headers=H)
        self.assertEqual(invalid.status_code,400)

    def test_text_first_then_symbol_uses_same_position(self):
        self.assertEqual(self.run_validation(apply=True).json['applied']['text_pending'],2)
        initial=self.client.get(f'/api/v1/files/{self.file}/marks').json
        self.assertEqual(len(initial),2)
        candidate={'x':.218,'y':.266,'score':.98,'raw_similarity':.98,
                   'shape':.95,'angle':0,'scale':1,'method':'raster','review_required':False}
        with patch('bauen.app.find_hybrid_matches',return_value=([candidate],{'vector':0,'raster':1,'both':0})):
            result=self.client.post(f'/api/v1/files/{self.file}/auto-count-pdf',
                json={'page':0,'category_id':'TEL-002','template':{'x':.20,'y':.24,'width':.05,'height':.05}},headers=H)
        self.assertEqual(result.status_code,200,result.json)
        self.assertEqual(result.json['found'],0)
        self.assertEqual(result.json['linked_to_text'],1)
        after=self.client.get(f'/api/v1/files/{self.file}/marks').json
        self.assertEqual(len(after),2)
        linked=next(m for m in after if m['attrs']['nomenclature_validation']['code']=='TM2')
        self.assertEqual(linked['category_id'],'TEL-002')
        self.assertEqual(linked['status'],'pending')
        self.assertIn('symbol_evidence',linked['attrs'])


if __name__=='__main__':unittest.main()
