import io,json,math,tempfile,unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch
import fitz,ezdxf
from openpyxl import load_workbook
from bauen.app import create_app
H={'X-Bauen-Client':'1'}

def make_dxf(path):
    d=ezdxf.new('R2018');d.layers.new('SDAI',dxfattribs={'color':1});d.layers.new('OCULTO',dxfattribs={'flags':1})
    b=d.blocks.new('DETECTOR');b.add_circle((0,0),2);b.add_attdef('TAG',(0,3),height=1)
    m=d.modelspace();m.add_lwpolyline([(0,0),(200,0),(200,150),(0,150)],close=True)
    a=m.add_blockref('DETECTOR',(10,20),dxfattribs={'layer':'SDAI'});a.add_auto_attribs({'TAG':'D-01'})
    m.add_blockref('DETECTOR',(40,40),dxfattribs={'layer':'SDAI','row_count':2,'column_count':3,'row_spacing':10,'column_spacing':10})
    b2=d.blocks.new('CONJUNTO');b2.add_blockref('DETECTOR',(5,0))
    m.add_blockref('CONJUNTO',(100,100),dxfattribs={'layer':'SDAI','rotation':90,'xscale':2,'yscale':2})
    m.add_blockref('DETECTOR',(150,90),dxfattribs={'layer':'OCULTO'})
    x=d.blocks.new('REFERENCIA');x.block.dxf.flags=4;x.block.dxf.xref_path='missing.dwg';m.add_blockref('REFERENCIA',(20,80))
    d.layouts.new('Prancha teste');d.saveas(path)

class AppTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.app=create_app(self.root/'data');self.app.testing=True;self.c=self.app.test_client()
        self.project=self.c.post('/api/v1/projects',json={'name':'Projeto teste'},headers=H).json['id']
        self.pdf=self.root/'test.pdf';d=fitz.open();p=d.new_page(width=600,height=400);p.insert_text((50,70),'DETECTOR - LEGENDA');p.draw_circle((100,150),5);p=d.new_page(width=300,height=400);p.insert_text((40,80),'ROTATED');p.set_rotation(90);d.save(self.pdf);d.close()
    def tearDown(self):self.temp.cleanup()
    def upload(self,p):
        with p.open('rb') as f:return self.c.post(f'/api/v1/projects/{self.project}/files',data={'file':(f,p.name)},headers=H)
    def file(self):
        r=self.upload(self.pdf);self.assertEqual(r.status_code,201,r.json);return r.json['id']
    def add(self,id,x=.2,y=.3,cat='SDAI-001'):return self.c.post(f'/api/v1/files/{id}/marks',json={'page':0,'x':x,'y':y,'category_id':cat},headers=H)
    def update(self,marks,**updates):return self.c.patch('/api/v1/marks',json={'changes':[{'id':m['id'],'version':m['version']} for m in marks],'updates':updates},headers=H)
    def test_pdf_review_persistence_export(self):
        id=self.file();f=self.c.get(f'/api/v1/projects/{self.project}/files').json[0]
        self.assertEqual(len(f['metadata']['pages']),2);self.assertTrue(any(t['text']=='DETECTOR' for t in f['metadata']['pages'][0]['texts']))
        self.assertEqual(self.c.get(f'/api/v1/files/{id}/marks').json,[])
        drawing=self.c.get(f'/api/v1/files/{id}/pages/0/drawing');self.assertEqual(drawing.status_code,200);self.assertEqual(drawing.mimetype,'image/png');self.assertTrue(drawing.data.startswith(b'\x89PNG'));drawing.close()
        a=self.add(id).json;self.add(id,.4,.6);self.assertEqual(self.add(id).status_code,409)
        self.assertEqual(self.update([a],status='confirmed').status_code,200);self.assertEqual(self.update([a],status='rejected').status_code,409)
        fresh=create_app(self.root/'data').test_client();rows=fresh.get(f'/api/v1/files/{id}/marks').json;self.assertEqual(len(rows),2)
        export=fresh.get(f'/api/v1/projects/{self.project}/export.json').json;self.assertEqual(export['items'][0]['quantity'],1)
        wb=load_workbook(io.BytesIO(fresh.get(f'/api/v1/projects/{self.project}/export.xlsx').data));self.assertEqual(wb['Quantitativo confirmado']['E2'].value,1)
        self.assertEqual(wb['Pendências'].max_row,2);self.assertEqual(wb['Ocorrências confirmadas'].max_row,2);self.assertEqual(len(wb.sheetnames),7)
        self.assertIn('Qualidade do levantamento',wb.sheetnames)
        confirmed=next(m for m in rows if m['status']=='confirmed');self.update([confirmed],status='rejected')
        self.assertEqual(self.c.get(f'/api/v1/projects/{self.project}/export.json').json['items'],[])
    def test_validation_duplicate(self):
        id=self.file();self.assertEqual(self.upload(self.pdf).status_code,409)
        for x in [-.1,1.1,float('nan'),True]:self.assertEqual(self.add(id,x=x).status_code,400)
        self.assertEqual(self.add(id,cat='MISSING').status_code,400);self.assertEqual(self.c.post('/api/v1/projects',json={'name':'CSRF'}).status_code,403)
        self.assertEqual(self.c.get('/api/v1/health',headers={'Host':'evil.example'}).status_code,400)
        bad=self.root/'bad.pdf';bad.write_text('not pdf');self.assertEqual(self.upload(bad).status_code,400)
        self.assertEqual(len(list((self.root/'data/files').iterdir())),1)
    def test_dxf_arrays_nested_attributes(self):
        p=self.root/'test.dxf';make_dxf(p);r=self.upload(p);self.assertEqual(r.status_code,201,r.json)
        rows=self.c.get(f'/api/v1/files/{r.json["id"]}/marks').json;self.assertEqual(len(rows),9);self.assertTrue(all(m['status']=='pending' for m in rows))
        self.assertTrue(all(math.isfinite(m['x']) and math.isfinite(m['y']) for m in rows))
        tag=next(m for m in rows if m['attrs'].get('TAG')=='D-01');self.assertEqual(tag['attrs']['_cad_x'],10)
        nested=next(m for m in rows if abs(m['attrs']['_cad_x']-100)<.001);self.assertAlmostEqual(nested['attrs']['_cad_y'],110);self.assertEqual(nested['layer'],'SDAI')
        sources=self.c.get(f'/api/v1/files/{r.json["id"]}/auto-sources').json
        detector=next(s for s in sources if s['block']=='DETECTOR' and s['layer']=='SDAI')
        body={'category_id':'SDAI-001','sources':[detector]}
        preview=self.c.post(f'/api/v1/files/{r.json["id"]}/auto-count-cad/preview',json=body,headers=H)
        self.assertEqual(preview.status_code,200,preview.json)
        counted=self.c.post(f'/api/v1/files/{r.json["id"]}/auto-count-cad',json=dict(body,preview_token=preview.json['preview_token']),headers=H)
        self.assertEqual(counted.status_code,200,counted.json);self.assertEqual(counted.json['pending'],8)
        summary=self.c.get(f'/api/v1/projects/{self.project}/summary').json
        found=next(row for row in summary if row['id']=='SDAI-001');self.assertEqual((found['confirmed'],found['pending']),(0,8))

    def test_pdf_template_auto_count(self):
        symbols=self.root/'symbols.pdf';d=fitz.open();p=d.new_page(width=420,height=260)
        for x,y in [(40,50),(160,50),(280,50),(40,150),(160,150)]:
            p.draw_circle((x+9,y+9),9,color=(1,0,0),width=3);p.draw_line((x+9,y+18),(x+9,y+28),color=(1,0,0),width=3)
        # Símbolo geometricamente igual, mas em preto: não pode ser confundido com o detector vermelho.
        p.draw_circle((289,159),9,color=(0,0,0),width=3);p.draw_line((289,168),(289,178),color=(0,0,0),width=3)
        # Parte do símbolo em vermelho também não pode ser aceita como ocorrência completa.
        p.draw_circle((359,159),9,color=(1,0,0),width=3)
        d.save(symbols);d.close();r=self.upload(symbols);self.assertEqual(r.status_code,201,r.json)
        result=self.c.post(f'/api/v1/files/{r.json["id"]}/auto-count-pdf',json={'page':0,'category_id':'SDAI-001','template':{'x':38/420,'y':48/260,'width':24/420,'height':32/260},'min_score':.92},headers=H)
        self.assertEqual(result.status_code,200,result.json);self.assertEqual((result.json['found'],result.json['pending']),(5,5))
        result=self.c.post(f'/api/v1/files/{r.json["id"]}/auto-count-pdf',json={'page':0,'category_id':'SDAI-001','template':{'x':38/420,'y':48/260,'width':24/420,'height':32/260},'min_score':.92,'region':{'x':0,'y':0,'width':.5,'height':1}},headers=H)
        self.assertEqual(result.status_code,200,result.json);self.assertEqual(result.json['existing_retained'],5);self.assertEqual(result.json['found'],0)
        marks=self.c.get(f'/api/v1/files/{r.json["id"]}/marks').json;self.assertEqual(len(marks),5);self.assertTrue(all(m['source']=='pdf-auto' and m['status']=='pending' and .92<=m['attrs']['score']<=1 for m in marks))
    def test_pilot_dataset_export(self):
        id=self.file();box={'x':.15,'y':.25,'width':.08,'height':.08}
        positive=self.c.post(f'/api/v1/files/{id}/pilot-labels',json={'page':0,'category_id':'SDAI-001','label':'positive','box':box},headers=H)
        self.assertEqual(positive.status_code,201,positive.json)
        negative=self.c.post(f'/api/v1/files/{id}/pilot-labels',json={'page':0,'category_id':'SDAI-001','label':'negative','box':{'x':.3,'y':.25,'width':.08,'height':.08}},headers=H)
        self.assertEqual(negative.status_code,201,negative.json)
        status=self.c.get(f'/api/v1/projects/{self.project}/pilot').json;item=next(row for row in status['items'] if row['id']=='SDAI-001')
        self.assertEqual((status['total'],item['positives'],item['negatives'],item['files']),(2,1,1,1))
        result=self.c.get(f'/api/v1/projects/{self.project}/pilot/export.zip');self.assertEqual(result.status_code,200)
        archive=__import__('zipfile').ZipFile(io.BytesIO(result.data));self.assertIn('manifest.json',archive.namelist());self.assertEqual(len([name for name in archive.namelist() if name.endswith('.png')]),2)
    def test_dwg_manual_conversion(self):
        p=self.root/'source.dwg';p.write_bytes(b'AC1032'+bytes(32))
        with patch.dict('os.environ',{'BAUEN_ODA_PATH':''}):r=self.upload(p)
        self.assertEqual(r.status_code,201,r.json);self.assertEqual(r.json['status'],'awaiting_conversion')
        p=self.root/'converted.dxf';make_dxf(p)
        with p.open('rb') as f:r2=self.c.post(f'/api/v1/files/{r.json["id"]}/converted',data={'file':(f,p.name)},headers=H)
        self.assertEqual(r2.status_code,200,r2.json);f=self.c.get(f'/api/v1/projects/{self.project}/files').json[0];self.assertEqual(f['status'],'ready');self.assertEqual(f['kind'],'dwg');self.assertIn('validation_scope',f['metadata']['conversion'])
    def test_atomic_bulk_conflict(self):
        id=self.file();a=self.add(id).json;b=self.add(id,.5,.5).json;self.update([b],status='rejected')
        self.assertEqual(self.update([a,b],status='confirmed').status_code,409)
        rows=self.c.get(f'/api/v1/files/{id}/marks').json;self.assertEqual(next(m for m in rows if m['id']==a['id'])['status'],'pending')
    def test_formula_injection(self):
        self.c=create_app(self.root/'data',disciplines=('SDAI','=2+2')).test_client()
        cat=self.c.post('/api/v1/catalog',json={'name':'=1+1','discipline':'=2+2'},headers=H).json['id'];id=self.file();m=self.add(id,cat=cat).json;self.update([m],status='confirmed',note='=HYPERLINK("evil")')
        wb=load_workbook(io.BytesIO(self.c.get(f'/api/v1/projects/{self.project}/export.xlsx').data))
        for sheet in wb:
            for row in sheet:
                for cell in row:self.assertNotEqual(cell.data_type,'f',f'{sheet.title} {cell.coordinate}')
if __name__=='__main__':unittest.main(verbosity=2)
