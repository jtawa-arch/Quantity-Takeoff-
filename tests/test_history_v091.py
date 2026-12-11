import io,tempfile,unittest
from pathlib import Path
import fitz
from bauen.app import create_app
H={'X-Bauen-Client':'1'}
class HistoryTest(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.app=create_app(self.root);self.c=self.app.test_client()
  self.project=self.c.post('/api/v1/projects',json={'name':'History'},headers=H).json['id']
  doc=fitz.open();doc.new_page();raw=doc.tobytes();doc.close()
  self.file=self.c.post(f'/api/v1/projects/{self.project}/files',data={'file':(io.BytesIO(raw),'test.pdf')},headers=H).json['id']
 def tearDown(self):self.temp.cleanup()
 def add(self,x=.2):
  return self.c.post(f'/api/v1/files/{self.file}/marks',json={'page':0,'x':x,'y':.3,'category_id':'SDAI-001','status':'confirmed'},headers=H).json
 def restore(self,items):return self.c.post(f'/api/v1/files/{self.file}/restore-marks',json={'changes':items},headers=H)
 def item(self,m,expected,values):return {'id':m['id'],'version':m['version'],'expected':expected,'values':values}
 def test_undo_redo_and_save_persist(self):
  m=self.add();r=self.restore([self.item(m,{'status':'confirmed'},{'status':'rejected'})]);self.assertEqual(r.status_code,200,r.json)
  m=r.json['marks'][0];self.assertEqual(m['version'],2)
  r=self.restore([self.item(m,{'status':'rejected'},{'status':'confirmed'})]);self.assertEqual(r.status_code,200,r.json)
  saved=self.c.post(f'/api/v1/projects/{self.project}/save',headers=H);self.assertEqual(saved.status_code,200);self.assertEqual(saved.json['marks'],1)
  fresh=create_app(self.root).test_client();self.assertEqual(fresh.get(f'/api/v1/files/{self.file}/marks').json[0]['status'],'confirmed')
  self.assertTrue(any(e['action']=='project.save' for e in fresh.get(f'/api/v1/projects/{self.project}/audit').json))
 def test_batch_distinct_fields_and_atomic_conflict(self):
  a=self.add();b=self.add(.6)
  r=self.restore([self.item(a,{'note':''},{'note':'primeiro'}),self.item(b,{'status':'pending'},{'status':'rejected'})]);self.assertEqual(r.status_code,409)
  rows=self.c.get(f'/api/v1/files/{self.file}/marks').json;self.assertTrue(all(m['note']=='' and m['version']==1 for m in rows))
  r=self.restore([self.item(a,{'note':''},{'note':'primeiro'}),self.item(b,{'status':'confirmed'},{'status':'pending'})]);self.assertEqual(r.status_code,200,r.json)
  self.assertEqual(r.json['marks'][0]['note'],'primeiro');self.assertEqual(r.json['marks'][1]['status'],'pending')
  self.assertEqual(self.restore([self.item(a,{'note':''},{'note':'atrasado'})]).status_code,409)
 def test_validation_and_duplicate_redo(self):
  m=self.add()
  self.assertEqual(self.restore([self.item(m,{'x':.2},{'x':.4})]).status_code,400)
  self.assertEqual(self.restore([self.item(m,{'status':'confirmed'},{'status':'invalid'})]).status_code,400)
  change=self.item(m,{'status':'confirmed'},{'status':'rejected'})
  self.assertEqual(self.restore([change,change]).status_code,400)
  r=self.restore([change]);m=r.json['marks'][0];self.add()
  self.assertEqual(self.restore([self.item(m,{'status':'rejected'},{'status':'confirmed'})]).status_code,409)
  self.assertEqual(self.c.get(f'/api/v1/projects/{self.project}/export.json').json['items'][0]['quantity'],1)
 def test_null_category_and_save_validation(self):
  a=self.add();bad=self.item(a,{'category_id':'SDAI-001'},{'category_id':None})
  self.assertEqual(self.restore([bad]).status_code,400)
  bad['values']={'category_id':'MISSING'};self.assertEqual(self.restore([bad]).status_code,400)
  self.assertEqual(self.c.post('/api/v1/projects/missing/save',headers=H).status_code,404)
  self.assertEqual(self.c.post(f'/api/v1/projects/{self.project}/save').status_code,403)
 def test_category_restore_and_unclassified_pending(self):
  a=self.add();r=self.restore([self.item(a,{'category_id':'SDAI-001'},{'category_id':'SDAI-003'})]);self.assertEqual(r.status_code,200,r.json)
  a=r.json['marks'][0];r=self.restore([self.item(a,{'category_id':'SDAI-003','status':'confirmed'},{'category_id':None,'status':'pending'})]);self.assertEqual(r.status_code,200,r.json)
  a=r.json['marks'][0];r=self.restore([self.item(a,{'category_id':None,'status':'pending'},{'category_id':'SDAI-001','status':'confirmed'})]);self.assertEqual(r.status_code,200,r.json)
  self.assertEqual(r.json['marks'][0]['category_id'],'SDAI-001')
