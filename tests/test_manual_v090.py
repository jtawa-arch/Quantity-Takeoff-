"""Manual counts must persist, export and support audited exclusion."""
import io
import tempfile
import unittest
from pathlib import Path
import fitz
from openpyxl import load_workbook
from bauen.app import create_app
H={'X-Bauen-Client':'1'}
class ManualTakeoffTest(unittest.TestCase):
    def test_manual_status_pages_export_and_undo(self):
        with tempfile.TemporaryDirectory() as folder:
            app=create_app(Path(folder));c=app.test_client()
            project=c.post('/api/v1/projects',json={'name':'Manual'},headers=H).json['id']
            doc=fitz.open();doc.new_page();doc.new_page(width=400,height=600)
            file=c.post(f'/api/v1/projects/{project}/files',data={'file':(io.BytesIO(doc.tobytes()),'manual.pdf')},headers=H).json['id'];doc.close()
            def add(**extra):
                return c.post(f'/api/v1/files/{file}/marks',json={'page':0,'x':.2,'y':.3,'category_id':'SDAI-001',**extra},headers=H)
            first=add(status='confirmed');self.assertEqual(first.status_code,201);a=first.json
            self.assertEqual(a['status'],'confirmed');self.assertEqual(add(status='confirmed').status_code,409)
            self.assertEqual(add(x=.5,status='rejected').status_code,400)
            self.assertEqual(add(x=.5,status='inventado').status_code,400)
            pending=add(x=.6).json;self.assertEqual(pending['status'],'pending')
            second=add(page=1,status='confirmed').json
            fresh=create_app(Path(folder)).test_client()
            self.assertEqual(len(fresh.get(f'/api/v1/files/{file}/marks').json),3)
            exported=fresh.get(f'/api/v1/projects/{project}/export.json').json
            self.assertEqual(exported['items'][0]['quantity'],2)
            wb=load_workbook(io.BytesIO(fresh.get(f'/api/v1/projects/{project}/export.xlsx').data))
            self.assertEqual(wb['Quantitativo confirmado']['E2'].value,2)
            r=c.patch('/api/v1/marks',json={'changes':[{'id':second['id'],'version':second['version']}],'updates':{'status':'rejected'}},headers=H)
            self.assertEqual(r.status_code,200)
            self.assertEqual(c.get(f'/api/v1/projects/{project}/export.json').json['items'][0]['quantity'],1)
            self.assertTrue(any(e['action']=='mark.update' for e in c.get(f'/api/v1/projects/{project}/audit').json))
