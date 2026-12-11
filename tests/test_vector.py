"""Teste realista do reconhecimento vetorial, inclusive PDF com rotação interna.
Executar: python -m unittest discover -s tests -p test_vector.py -v
"""
import tempfile
import unittest
from pathlib import Path
import fitz
from bauen.vector_match import pdf_vector_matches

class VectorPdfTests(unittest.TestCase):
    def test_rotated_page_270_repeated_symbols(self):
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp)/'rotated.pdf'
            doc=fitz.open()
            page=doc.new_page(width=360,height=550)
            points=[(70,70),(165,70),(70,180),(165,180),(75,310)]
            for x,y in points:
                # Distinct small multi-path glyphs, not bitmap templates.
                page.draw_line((x-6,y),(x,y-6),color=(0,0,1),width=.65)
                page.draw_line((x,y-6),(x+6,y),color=(0,0,1),width=.65)
                page.draw_line((x+6,y),(x,y+6),color=(0,0,1),width=.65)
                page.draw_line((x,y+6),(x-6,y),color=(0,0,1),width=.65)
            page.draw_circle((270,270),6,color=(1,0,0),width=1)
            page.set_rotation(270)
            doc.save(target);doc.close()
            with fitz.open(target) as pdf:
                page=pdf[0]
                r=fitz.Rect(60,60,80,80)*page.rotation_matrix
                box={'x':r.x0/page.rect.width,'y':r.y0/page.rect.height,
                     'width':r.width/page.rect.width,'height':r.height/page.rect.height}
            found=pdf_vector_matches(target,0,box)
            self.assertIsNotNone(found)
            self.assertEqual(len(found),5,found)
            self.assertTrue(all(m['method']=='vector' for m in found))

    def test_nearby_symbols_with_small_path_variation(self):
        """Two neighbors must remain separate even when PDF paths drift."""
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp)/'varied.pdf'
            doc=fitz.open();page=doc.new_page(width=340,height=260)
            placements=[(45,60),(78,60),(175,60),(45,160),(175,160)]
            for n,(x,y) in enumerate(placements):
                shift=0 if n==0 else (.12 if n%2 else -.18)
                color=(0,.10,1) if n%2 else (0,.08,.97)
                page.draw_line((x-7,y-6),(x+7+shift,y-6),color=color,width=.6)
                page.draw_line((x+7,y-6),(x+7,y+6+shift),color=color,width=.6)
                page.draw_line((x+7,y+6),(x-7-shift,y+6),color=color,width=.6)
                page.draw_line((x-7,y+6),(x-7,y-6-shift),color=color,width=.6)
                page.draw_line((x-4,y),(x+4,y+shift),color=color,width=.6)
            # Geometric distractor: a different color cannot be counted.
            for a,b in [((240,60),(254,60)),((254,60),(254,72)),((254,72),(240,72)),((240,72),(240,60)),((243,66),(251,66))]:
                page.draw_line(a,b,color=(1,0,0),width=.6)
            page.set_rotation(270);doc.save(target);doc.close()
            with fitz.open(target) as pdf:
                p=pdf[0];r=fitz.Rect(35,50,55,70)*p.rotation_matrix
                box={'x':r.x0/p.rect.width,'y':r.y0/p.rect.height,
                     'width':r.width/p.rect.width,'height':r.height/p.rect.height}
            results=pdf_vector_matches(target,0,box)
            self.assertGreaterEqual(len(results),5,results)
            self.assertLessEqual(len(results),6,results)
            self.assertTrue(any(row['method']=='vector-flex' for row in results),results)

    def test_lorena_pdf_regression_when_available(self):
        # A planta do usuário é usada somente no ambiente de teste; NÃO está no ZIP.
        original=Path('/mnt/data/LORN-AUT-LO-1004_-TERR-R01.pdf')
        if not original.is_file():self.skipTest('PDF real disponível só no teste interno.')
        with fitz.open(original) as doc:
            p=doc[0]; self.assertEqual(p.rotation,270)
            W,H=p.rect.width,p.rect.height
        box={'x':1109/W,'y':1426/H,'width':17/W,'height':17/H}
        results=pdf_vector_matches(original,0,box)
        self.assertGreaterEqual(len(results),8,results)

    def test_lorena_green_flexible_recalls_more(self):
        original=Path('/mnt/data/LORN-AUT-LO-1004_-TERR-R01.pdf')
        if not original.is_file():self.skipTest('Planta real disponível só no ambiente de teste.')
        with fitz.open(original) as doc:
            p=doc[0];W,H=p.rect.width,p.rect.height
        box={'x':629/W,'y':1130/H,'width':18/W,'height':19/H}
        results=pdf_vector_matches(original,0,box)
        self.assertGreaterEqual(len(results),30,results)
        self.assertTrue(any(r['method']=='vector-flex' for r in results))

if __name__=='__main__':unittest.main()
