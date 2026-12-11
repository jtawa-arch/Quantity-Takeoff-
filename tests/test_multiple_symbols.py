"""Regressão: 12 categorias de símbolo em um único levantamento.

Testa reconhecimento vetorial com escala diferente de página, vários desenhos,
preto/cinza e a biblioteca sem o suposto limite de oito categorias.
"""
import tempfile
import unittest
from pathlib import Path
import fitz
from bauen.vector_match import pdf_vector_geometry,pdf_match_geometries

PALETTE=[(.18,.18,.18),(.48,.48,.48),(1,0,0),(0,.55,.95),
         (0,.7,.1),(.9,.45,0),(.65,0,.7),(.9,0,.5),
         (0,.65,.7),(.65,.3,0),(.45,.8,.05),(0,.2,.65)]

class MultipleModelsTest(unittest.TestCase):
    def test_twelve_classes_each_can_find_repeats(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'multi.pdf'; doc=fitz.open();page=doc.new_page(width=970,height=650)
            locations=[]
            for i,color in enumerate(PALETTE):
                col=i%4;row=i//4
                coords=[]
                for n in range(3):
                    x=35+col*238+n*57;y=30+row*205+n*43
                    coords.append((x,y))
                    # Graphic symbol: 4 coloured vector primitives with a
                    # distinct small feature, not text/bitmap or a single blob.
                    delta=i*.23
                    page.draw_line((x,y),(x+14+delta,y),color=color,width=.7)
                    page.draw_line((x+14+delta,y),(x+14+delta,y+12),color=color,width=.7)
                    page.draw_line((x+14+delta,y+12),(x,y+12),color=color,width=.7)
                    page.draw_line((x,y+12),(x,y),color=color,width=.7)
                    page.draw_line((x+2,y+4),(x+12,y+8+delta),color=color,width=.7)
                locations.append(coords)
            page.set_rotation(270)
            doc.save(path);doc.close()
            geom=pdf_vector_geometry(path,0)
            with fitz.open(path) as doc:
                page=doc[0];W,H=page.rect.width,page.rect.height
                boxes=[]
                for coords in locations:
                    x,y=coords[0]
                    rect=fitz.Rect(x-3,y-3,x+19,y+17)*page.rotation_matrix
                    boxes.append({'x':rect.x0/W,'y':rect.y0/H,'width':rect.width/W,'height':rect.height/H})
            hits=[]
            for b in boxes:
                found=pdf_match_geometries(geom,b,geom)
                hits.append(len(found))
            self.assertEqual(len(hits),12)
            self.assertTrue(all(count>=3 for count in hits),hits)

if __name__=='__main__':unittest.main()

class CrossFileTemplatesTest(unittest.TestCase):
    def test_reuses_model_in_second_pdf_and_rejects_other_colour(self):
        with tempfile.TemporaryDirectory() as folder:
            f1=Path(folder)/'origin.pdf';f2=Path(folder)/'floor2.pdf'
            for filename,coords in [(f1,[(40,40)]),(f2,[(100,80),(200,80),(100,160)])]:
                doc=fitz.open();p=doc.new_page(width=390,height=250)
                for x,y in coords:
                    color=(.5,.5,.5)
                    p.draw_line((x,y),(x+12,y),color=color,width=.8)
                    p.draw_line((x+12,y),(x+12,y+14),color=color,width=.8)
                    p.draw_line((x+12,y+14),(x,y+14),color=color,width=.8)
                    p.draw_line((x,y+14),(x,y),color=color,width=.8)
                    p.draw_line((x+3,y+3),(x+9,y+8),color=color,width=.8)
                # Distinct red glyph with identical geometry must not match.
                if filename==f2:
                    x,y=(300,160)
                    for a,b in [((x,y),(x+12,y)),((x+12,y),(x+12,y+14)),((x+12,y+14),(x,y+14)),((x,y+14),(x,y)),((x+3,y+3),(x+9,y+8))]:
                        p.draw_line(a,b,color=(1,0,0),width=.8)
                doc.save(filename);doc.close()
            a=pdf_vector_geometry(f1,0);b=pdf_vector_geometry(f2,0)
            box={'x':35/390,'y':35/250,'width':23/390,'height':24/250}
            found=pdf_match_geometries(a,box,b)
            self.assertEqual(len(found),3,found)
            self.assertTrue(all(m['method']=='vector-template' for m in found))
