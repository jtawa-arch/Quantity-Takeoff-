import io
import tempfile
import unittest
from pathlib import Path

import fitz
import numpy as np
from PIL import Image
from bauen.graphics import render_detail, MAX_PIXELS, MAX_SIDE
from bauen.app import create_app

H={'X-Bauen-Client':'1'}

class GraphicsTests(unittest.TestCase):
    def test_rotated_crop_alignment_and_bounds(self):
        with tempfile.TemporaryDirectory() as tmp:
            for angle in (0,90,180,270):
                path=Path(tmp)/f'{angle}.pdf'
                with fitz.open() as doc:
                    p=doc.new_page(width=400,height=300)
                    p.draw_circle((100,120),8,color=(1,0,0),fill=(1,0,0))
                    p.set_rotation(angle)
                    center=fitz.Point(100,120)*p.rotation_matrix
                    W,Hh=p.rect.width,p.rect.height
                    doc.save(path)
                region=dict(x=(center.x-25)/W,y=(center.y-25)/Hh,width=50/W,height=50/Hh)
                png,bounds,size=render_detail(path,0,region,5)
                a=np.array(Image.open(io.BytesIO(png)))
                yy,xx=np.where((a[:,:,0]>200)&(a[:,:,1]<80))
                self.assertGreater(len(xx),50)
                px=bounds[0]+(xx.mean()+.5)/size[0]*bounds[2]
                py=bounds[1]+(yy.mean()+.5)/size[1]*bounds[3]
                self.assertAlmostEqual(px,center.x/W,delta=.001)
                self.assertAlmostEqual(py,center.y/Hh,delta=.001)
                _,_,large=render_detail(path,0,dict(x=0,y=0,width=1,height=1),12)
                self.assertLessEqual(large[0]*large[1],MAX_PIXELS)
                self.assertLessEqual(max(large),MAX_SIDE)

    def test_detail_api_validation_and_no_count_mutation(self):
        with tempfile.TemporaryDirectory() as tmp:
            app=create_app(Path(tmp)/'data');c=app.test_client()
            project=c.post('/api/v1/projects',headers=H,json={'name':'Zoom'}).json['id']
            d=fitz.open();d.new_page(width=400,height=300).draw_circle((70,70),8);raw=d.tobytes();d.close()
            fid=c.post(f'/api/v1/projects/{project}/files',headers=H,data={'file':(io.BytesIO(raw),'zoom.pdf')}).json['id']
            url=f'/api/v1/files/{fid}/pages/0/detail'
            for params in ('x=nan&y=0&width=.1&height=.1','x=-1&y=0&width=.1&height=.1','x=0&y=0&width=1&height=1&scale=100',''):
                self.assertEqual(c.get(url+'?'+params).status_code,400)
            response=c.get(url+'?x=0&y=0&width=1&height=1&scale=2')
            self.assertEqual(response.status_code,200)
            self.assertEqual(response.mimetype,'image/png')
            self.assertIn('X-Bauen-Bounds',response.headers)
            self.assertEqual(c.get(f'/api/v1/files/{fid}/marks').json,[])
            self.assertEqual(c.get(url.replace('/0/','/99/')+'?x=0&y=0&width=1&height=1').status_code,404)

if __name__=='__main__':unittest.main()
