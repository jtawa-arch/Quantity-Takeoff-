"""Reference integrity, independent snapshots and meaningful error counts.

All annotated data in these tests are synthetic. No human drawing accuracy is
claimed by these fixtures.
"""
import copy
import io
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import fitz
from openpyxl import load_workbook
from bauen.app import create_app
from bauen.db import connect, uid, now
from bauen.evaluation import evaluate
from bauen.storage import staged_import, install_stage

H={'X-Bauen-Client':'1'}


class QualityTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.app=create_app(self.root/'data');self.c=self.app.test_client()
        self.ref=self.project('Referência sintética')
        self.pred=self.project('Motor em projeto independente')
        with fitz.open() as doc:
            doc.new_page(width=600,height=400).insert_text((40,40),'SYNTHETIC TEST')
            self.pdf=doc.tobytes()
        self.ref_file=self.upload(self.ref);self.pred_file=self.upload(self.pred)
        self.reference_points=[]
        for x,y in [(.1,.2),(.3,.4),(.6,.7)]:
            self.reference_points.append(self.c.post(f'/api/v1/files/{self.ref_file}/marks',headers=H,
                json={'page':0,'x':x,'y':y,'category_id':'SDAI-001','status':'confirmed'}).json)
        self.gold=self.freeze().json

    def tearDown(self):self.tmp.cleanup()

    def project(self,name):
        return self.c.post('/api/v1/projects',headers=H,json={'name':name}).json['id']

    def upload(self,project):
        return self.c.post(f'/api/v1/projects/{project}/files',headers=H,
            data={'file':(io.BytesIO(self.pdf),'synthetic.pdf')}).json['id']

    def freeze(self,**changes):
        body=dict(name='Fixture de três pontos',reviewer='Fixture sintética; não revisão humana',complete=True,
                  scopes=[dict(file_id=self.ref_file,page=0,category_id='SDAI-001')])
        body.update(changes)
        return self.c.post(f'/api/v1/projects/{self.ref}/quality/ground-truth',headers=H,json=body)

    def prediction(self,x,y,**updates):
        row=dict(id=uid(),file_id=self.pred_file,page=0,x=x,y=y,category_id='SDAI-001',source='pdf-auto',
            source_key=uid(),status='pending',version=1,created=now(),updated=now())
        row.update(updates)
        with connect(self.app.config['DB_PATH']) as db:
            keys=','.join(row);params=','.join('?' for _ in row)
            db.execute(f'INSERT INTO marks({keys}) VALUES({params})',tuple(row.values()))
        return row

    def score(self,project=None,**changes):
        body=dict(name='Teste sintético de erros',ground_truth_id=self.gold['id'],
                  prediction_stage='raw',independent=True,sources=['pdf-auto'],tolerance_pt=6)
        body.update(changes)
        return self.c.post(f'/api/v1/projects/{project or self.pred}/quality/evaluate',headers=H,json=body)

    def snapshot(self,result):
        return self.c.get(f'/api/v1/projects/{self.pred}/quality/runs/{result["id"]}.json').json

    def test_metrics_duplicate_false_positive_omission_and_snapshot(self):
        a=self.prediction(.1,.2);self.prediction(.101,.2);self.prediction(.3,.4);self.prediction(.9,.9)
        result=self.score();self.assertEqual(201,result.status_code,result.json)
        data=result.json;metrics=data['candidate_metrics']
        self.assertEqual((metrics['tp'],metrics['fp'],metrics['fn']),(2,2,1))
        self.assertEqual(metrics['precision'],.5);self.assertAlmostEqual(metrics['recall'],2/3)
        snapshot=self.snapshot(data)
        repeated=evaluate(snapshot['ground_truth'],snapshot['predictions'],6,['pdf-auto'])
        self.assertEqual(repeated['candidate_metrics'],metrics)
        # Subsequent live edits cannot change the saved evaluation.
        changed=self.c.patch('/api/v1/marks',headers=H,json={'changes':[{'id':a['id'],'version':1}],
                             'updates':{'status':'rejected'}})
        self.assertEqual(200,changed.status_code)
        self.assertEqual(snapshot,self.snapshot(data))
        self.assertEqual(409,self.score().status_code)
        reviewed=self.score(prediction_stage='reviewed')
        self.assertEqual(201,reviewed.status_code);self.assertTrue(reviewed.json['warnings'])

    def test_truth_is_frozen_and_shared_between_projects_by_pdf_hash(self):
        downloaded=self.c.get(f'/api/v1/projects/{self.pred}/quality/ground-truth/{self.gold["id"]}.json').json
        self.assertEqual(len(downloaded['scopes'][0]['points']),3)
        point=self.reference_points[0]
        self.c.patch('/api/v1/marks',headers=H,json={'changes':[{'id':point['id'],'version':point['version']}],
                                                'updates':{'status':'rejected'}})
        same=self.c.get(f'/api/v1/projects/{self.pred}/quality/ground-truth/{self.gold["id"]}.json').json
        self.assertEqual(downloaded,same)
        listing=self.c.get(f'/api/v1/projects/{self.pred}/quality').json
        self.assertTrue(listing['ground_truths'][0]['compatible'])
        self.assertTrue(listing['ground_truths'][0]['independent_project'])
        self.assertEqual(1,listing['registered_reference_pages'])
        revised=self.freeze();self.assertEqual(201,revised.status_code)
        self.assertNotEqual(revised.json['sha256'],self.gold['sha256'])

    def test_references_require_complete_and_no_pending_or_unreviewed_auto(self):
        self.assertEqual(400,self.freeze(complete=False).status_code)
        self.assertEqual(400,self.freeze(reviewer='').status_code)
        self.c.post(f'/api/v1/files/{self.ref_file}/marks',headers=H,
                    json={'page':0,'x':.8,'y':.8,'category_id':'SDAI-001','status':'pending'})
        self.assertEqual(400,self.freeze().status_code)
        with connect(self.app.config['DB_PATH']) as db:
            db.execute("UPDATE marks SET status='confirmed',source='pdf-auto' WHERE file_id=?",(self.ref_file,))
        self.assertEqual(400,self.freeze().status_code)
        self.assertEqual(201,self.freeze(allow_reviewed_auto=True).status_code)

    def test_project_cannot_evaluate_its_own_reference(self):
        self.assertEqual(409,self.score(project=self.ref).status_code)
        self.assertEqual(400,self.score(independent=False).status_code)
        self.assertEqual(400,self.score(sources=['manual']).status_code)
        self.assertEqual(400,self.score(sources=[{}]).status_code)

    def test_missing_pdf_and_wrong_dimensions_fail_clearly(self):
        other=self.project('Sem o PDF de referência')
        self.assertEqual(400,self.score(project=other).status_code)
        truth=self.c.get(f'/api/v1/projects/{self.pred}/quality/ground-truth/{self.gold["id"]}.json').json
        truth['scopes'][0]['width']=999
        imported=self.c.post(f'/api/v1/projects/{self.pred}/quality/import',headers=H,
            json={'name':'Dimensão incompatível','ground_truth':truth})
        self.assertEqual(201,imported.status_code)
        self.assertEqual(400,self.score(ground_truth_id=imported.json['id']).status_code)

    def test_empty_predictions_are_omissions_and_zero_truth_is_not_perfection(self):
        result=self.score();self.assertEqual(201,result.status_code,result.json)
        metrics=result.json['candidate_metrics']
        self.assertEqual((metrics['tp'],metrics['fp'],metrics['fn']),(0,0,3))
        self.assertIsNone(metrics['precision']);self.assertEqual(metrics['recall'],0)
        zero=self.freeze(name='Categoria vazia, conferida sinteticamente',
            scopes=[dict(file_id=self.ref_file,page=0,category_id='SDAI-002')]).json
        result=self.score(ground_truth_id=zero['id'])
        self.assertEqual(201,result.status_code)
        self.assertIsNone(result.json['candidate_metrics']['recall'])

    def test_excel_json_and_audit_preserve_parameters(self):
        self.prediction(.1,.2)
        result=self.score(name='=HYPERLINK("bad")');self.assertEqual(201,result.status_code,result.json)
        response=self.c.get(f'/api/v1/projects/{self.pred}/quality/runs/{result.json["id"]}.xlsx')
        self.assertEqual(200,response.status_code)
        wb=load_workbook(io.BytesIO(response.data));self.assertEqual(len(wb.sheetnames),3)
        self.assertTrue(wb['Precisão do motor']['B2'].value.startswith("'="))
        events=self.c.get(f'/api/v1/projects/{self.pred}/audit').json
        self.assertTrue(any(e['action']=='quality.evaluate' for e in events))
        self.assertEqual(404,self.c.get(f'/api/v1/projects/{self.ref}/quality/runs/{result.json["id"]}.json').status_code)

    def test_import_is_validated_and_deduplicated(self):
        valid=self.c.get(f'/api/v1/projects/{self.ref}/quality/ground-truth/{self.gold["id"]}.json').json
        url=f'/api/v1/projects/{self.pred}/quality/import'
        self.assertEqual(409,self.c.post(url,headers=H,json={'name':'Cópia','ground_truth':valid}).status_code)
        for bad in [None,{},dict(valid,reviewed_by=''),dict(valid,scopes=[]),dict(valid,scopes=[dict(valid['scopes'][0],points=[{'id':'bad','x':2,'y':.1}])])]:
            self.assertEqual(400,self.c.post(url,headers=H,json={'name':'Inválido','ground_truth':bad}).status_code)
        self.assertEqual(403,self.c.post(url,json={}).status_code)

    def test_archived_projects_reject_mutations_and_removed_file_not_used(self):
        point=self.prediction(.1,.2)
        with connect(self.app.config['DB_PATH']) as db:db.execute('UPDATE files SET removed=1 WHERE id=?',(self.pred_file,))
        self.assertEqual(400,self.score().status_code)
        with connect(self.app.config['DB_PATH']) as db:db.execute('UPDATE projects SET archived=1 WHERE id=?',(self.pred,))
        self.assertEqual(409,self.score().status_code)

    def test_reference_and_prediction_integrity_are_checked(self):
        result=self.score().json
        with connect(self.app.config['DB_PATH']) as db:
            db.execute("UPDATE quality_runs SET prediction_json='{}' WHERE id=?",(result['id'],))
        self.assertEqual(409,self.c.get(f'/api/v1/projects/{self.pred}/quality/runs/{result["id"]}.json').status_code)
        with connect(self.app.config['DB_PATH']) as db:
            db.execute("UPDATE quality_ground_truth SET truth_json='{}' WHERE id=?",(self.gold['id'],))
        self.assertEqual(409,self.score().status_code)

    def test_quality_survives_backup_restore_and_new_app(self):
        self.prediction(.1,.2);result=self.score().json
        backup=self.c.post('/api/v1/backups',headers=H,json={}).json
        target=self.root/'restored'
        with staged_import(self.root/'data'/'backups'/backup['name']) as (stage,manifest):install_stage(stage,target)
        restored=create_app(target).test_client()
        got=restored.get(f'/api/v1/projects/{self.pred}/quality/runs/{result["id"]}.json')
        self.assertEqual(200,got.status_code,got.json)
        self.assertEqual(result['candidate_metrics'],got.json['evaluation']['candidate_metrics'])

    def test_evaluation_runs_in_background(self):
        path=f'/projects/{self.pred}/quality/evaluate'
        body=dict(name='Tarefa de teste',ground_truth_id=self.gold['id'],prediction_stage='raw',independent=True)
        task=self.c.post('/api/v1/tasks',headers=H,json={'path':path,'body':body})
        self.assertEqual(202,task.status_code,task.json)
        deadline=time.monotonic()+5
        while time.monotonic()<deadline:
            job=self.c.get('/api/v1/tasks/'+task.json['id']).json
            if job['status'] not in ('queued','running'):break
            time.sleep(.01)
        self.assertEqual('completed',job['status'],job)
        self.assertEqual(3,job['result']['candidate_metrics']['fn'])

    def test_cancelled_evaluation_does_not_save_a_partial_report(self):
        entered=threading.Event();release=threading.Event()
        def slow(*args,**kwargs):
            entered.set();release.wait(5)
            return evaluate(*args,**kwargs)
        body=dict(name='Cancelável',ground_truth_id=self.gold['id'],prediction_stage='raw',independent=True)
        with patch('bauen.quality.evaluate',side_effect=slow):
            job=self.c.post('/api/v1/tasks',headers=H,json={'path':f'/projects/{self.pred}/quality/evaluate','body':body}).json
            self.assertTrue(entered.wait(3))
            try:
                self.c.delete('/api/v1/tasks/'+job['id'],headers=H)
            finally:release.set()
            deadline=time.monotonic()+5
            while time.monotonic()<deadline:
                status=self.c.get('/api/v1/tasks/'+job['id']).json
                if status['status'] not in ('queued','running'):break
                time.sleep(.01)
            self.assertEqual('cancelled',status['status'])
        self.assertEqual([],self.c.get(f'/api/v1/projects/{self.pred}/quality').json['runs'])

    def test_upgrade_from_v013_keeps_marks_and_makes_backup(self):
        dbpath=self.app.config['DB_PATH']
        with connect(dbpath) as db:
            db.execute('DROP TABLE quality_runs');db.execute('DROP TABLE quality_ground_truth')
        upgraded=create_app(self.root/'data').test_client()
        self.assertEqual(3,len(upgraded.get(f'/api/v1/files/{self.ref_file}/marks').json))
        self.assertTrue(list((self.root/'data'/'backups').glob('*.zip')))
        with connect(dbpath) as db:self.assertIsNotNone(db.execute("SELECT name FROM sqlite_master WHERE name='quality_runs'").fetchone())


if __name__=='__main__':unittest.main()
