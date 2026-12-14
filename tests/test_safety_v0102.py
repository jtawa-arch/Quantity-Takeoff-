"""Nada entra confirmado pela busca: motor -> SQLite -> JSON/Excel -> revisão."""
import io
import tempfile
import unittest
from pathlib import Path

import fitz
from openpyxl import load_workbook
from bauen import __version__
from bauen.app import create_app

H={'X-Bauen-Client':'1'}
BOX={'x':38/420,'y':48/260,'width':24/420,'height':32/260}


class ConfirmationPolicyTests(unittest.TestCase):
    def test_every_result_stays_pending_until_the_user_confirms(self):
        for color in ((0,0,0),(.45,.45,.45),(1,0,0)):
            with self.subTest(color=color),tempfile.TemporaryDirectory() as folder:
                app=create_app(Path(folder)/'data');client=app.test_client()
                project=client.post('/api/v1/projects',json={'name':'Monocromáticos'},headers=H).json['id']
                doc=fitz.open();page=doc.new_page(width=420,height=260)
                # Last copy plays the role of a legend: geometry cannot tell it apart.
                for x,y in [(40,50),(160,50),(280,50),(40,150),(160,150),(280,150)]:
                    page.draw_circle((x+9,y+9),9,color=color,width=3)
                    page.draw_line((x+9,y+18),(x+9,y+28),color=color,width=3)
                pdf=doc.tobytes();doc.close()
                upload=client.post(f'/api/v1/projects/{project}/files',
                    data={'file':(io.BytesIO(pdf),'mono.pdf')},headers=H)
                self.assertEqual(upload.status_code,201,upload.json);file=upload.json['id']
                result=client.post(f'/api/v1/files/{file}/auto-count-pdf',
                    json={'page':0,'category_id':'SDAI-001','template':BOX,'min_score':.92},headers=H)
                self.assertEqual(result.status_code,200,result.json)
                self.assertEqual((result.json['found'],result.json['pending']),(6,6))
                self.assertEqual(result.json['diagnostics']['layer'],'vector')
                export=client.get(f'/api/v1/projects/{project}/export.json').json
                self.assertEqual(export['items'],[])
                self.assertEqual(export['application_version'],__version__)
                self.assertTrue(all(m['status']=='pending' and m['attrs']['score']>=.92 for m in export['occurrences']))
                wb=load_workbook(io.BytesIO(client.get(f'/api/v1/projects/{project}/export.xlsx').data))
                self.assertEqual(wb['Quantitativo confirmado'].max_row,1)
                self.assertEqual(wb['Pendências'].max_row,7)
                self.assertIn(('Versão do aplicativo',__version__),list(wb['Critérios e arquivos'].values))
                home=client.get('/');self.assertIn(('v'+__version__).encode(),home.data)
                self.assertNotIn(b'{{',home.data)
                self.assertEqual(client.get('/api/v1/health').json['version'],__version__)
                # The reviewer can explicitly confirm one copy; re-search keeps that decision.
                m=export['occurrences'][0]
                changed=client.patch('/api/v1/marks',json={'changes':[{'id':m['id'],'version':m['version']}],
                    'updates':{'status':'confirmed'}},headers=H)
                self.assertEqual(changed.status_code,200,changed.json)
                repeat=client.post(f'/api/v1/files/{file}/auto-count-pdf',
                    json={'page':0,'category_id':'SDAI-001','template':BOX,'min_score':.92},headers=H)
                self.assertEqual(repeat.json['found'],0)
                self.assertEqual(client.get(f'/api/v1/projects/{project}/export.json').json['items'][0]['quantity'],1)


if __name__=='__main__':unittest.main()
