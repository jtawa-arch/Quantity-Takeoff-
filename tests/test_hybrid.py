"""Hybrid motor regressions: independent engines, cross-file reuse, dedup and safety."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import fitz
from PIL import Image, ImageDraw
from bauen.hybrid_match import merge_evidence, find_hybrid_matches, match_saved_symbol
from bauen.vector_match import pdf_vector_geometry

class HybridTests(unittest.TestCase):
    def test_fusion_preserves_unique_candidates_and_evidence(self):
        box={'x':.10,'y':.10,'width':.04,'height':.04}
        v=[{'x':.20,'y':.2,'score':.96,'method':'vector'},
           {'x':.4,'y':.2,'score':.95,'method':'vector-flex'}]
        r=[{'x':.201,'y':.201,'score':.89,'method':'raster'},
           {'x':.6,'y':.2,'score':.93,'method':'raster'}]
        fused=merge_evidence(v,r,1000,1000,box,chromatic_sample=True)
        self.assertEqual(len(fused),3)
        together=[m for m in fused if len(m['evidence'])==2]
        self.assertEqual(len(together),1)
        self.assertEqual(together[0]['method'],'hybrid')
        self.assertFalse(together[0]['review_required'])
        self.assertTrue(all(m['review_required'] for m in fused if len(m['evidence'])==1))

    def test_independent_engines_run_even_when_vector_detects(self):
        with tempfile.TemporaryDirectory() as folder:
            f=Path(folder)/'test.pdf'; image=Path(folder)/'x.png'
            doc=fitz.open();doc.new_page(width=200,height=200);doc.save(f);doc.close()
            image.write_bytes(b'unused by mocks')
            vec=[{'x':.2,'y':.3,'score':.95,'method':'vector'}]
            ras=[{'x':.6,'y':.7,'score':.94,'method':'raster'}]
            b={'x':.1,'y':.1,'width':.1,'height':.1}
            with patch('bauen.hybrid_match.pdf_vector_matches',return_value=vec) as vm,\
                 patch('bauen.hybrid_match.pdf_template_matches',return_value=ras) as im:
                out,report=find_hybrid_matches(f,0,image,b)
            vm.assert_called_once();im.assert_called_once()
            self.assertEqual(report['merged'],2)
            self.assertEqual(len(out),2)

    def test_mixed_vector_and_embedded_bitmap_symbols_are_both_counted(self):
        with tempfile.TemporaryDirectory() as folder:
            folder=Path(folder)
            base=folder/'base.pdf';mixed=folder/'mixed.pdf';preview=folder/'page.png'
            doc=fitz.open();page=doc.new_page(width=500,height=300)
            for x,y in [(60,60),(180,60)]:
                page.draw_rect(fitz.Rect(x-9,y-9,x+9,y+9),color=(0,0,1),width=1)
                page.draw_line((x-7,y),(x+7,y),color=(0,0,1),width=1)
                page.draw_line((x,y-7),(x,y+7),color=(0,0,1),width=1)
            doc.save(base);doc.close()
            with fitz.open(base) as doc:
                glyph=doc[0].get_pixmap(matrix=fitz.Matrix(2,2),
                    clip=fitz.Rect(48,48,72,72),alpha=False).tobytes('png')
            with fitz.open(base) as doc:
                page=doc[0]
                for x,y in [(300,60),(420,60)]:
                    page.insert_image(fitz.Rect(x-12,y-12,x+12,y+12),stream=glyph)
                doc.save(mixed)
            with fitz.open(mixed) as doc:
                doc[0].get_pixmap(matrix=fitz.Matrix(2,2),alpha=False).save(preview)
            box={'x':48/500,'y':48/300,'width':24/500,'height':24/300}
            from bauen.vector_match import pdf_vector_matches
            old=pdf_vector_matches(mixed,0,box) or []
            results,diag=find_hybrid_matches(mixed,0,preview,box,.78)
            self.assertEqual(len(old),2)
            self.assertEqual(len(results),4)
            self.assertEqual(diag['vector'],2)
            self.assertEqual(diag['raster'],4)
            self.assertEqual(diag['both'],2)
            # Exact, strongly colored copies can be accepted automatically.
            self.assertEqual(sum(m['review_required'] for m in results),0)

    def test_reuse_visual_model_on_raster_pdf_with_no_vectors(self):
        with tempfile.TemporaryDirectory() as folder:
            f=Path(folder);a=f/'source.pdf';b=f/'target.pdf'
            src=Image.new('RGB',(360,220),'white')
            ink=ImageDraw.Draw(src)
            for x,y in [(40,35),(200,35)]:
                ink.rectangle((x,y,x+17,y+19),outline=(5,5,5),width=2)
                ink.line((x+4,y+10,x+13,y+10),fill=(5,5,5),width=2)
            src.save(f/'source.png')
            target=Image.new('RGB',(360,220),'white')
            out=ImageDraw.Draw(target)
            for x,y in [(40,35),(200,35),(40,115),(200,115)]:
                out.rectangle((x,y,x+17,y+19),outline=(5,5,5),width=2)
                out.line((x+4,y+10,x+13,y+10),fill=(5,5,5),width=2)
            target.save(f/'target.png')
            for path,png in [(a,'source.png'),(b,'target.png')]:
                d=fitz.open();page=d.new_page(width=360,height=220)
                page.insert_image(page.rect,filename=str(f/png));d.save(path);d.close()
            source_geom=pdf_vector_geometry(a,0);target_geom=pdf_vector_geometry(b,0)
            self.assertEqual(len(source_geom[0]),0)
            box={'x':38/360,'y':33/220,'width':23/360,'height':23/220}
            matches=match_saved_symbol(source_geom,box,target_geom,f/'source.png',f/'target.png',.78)
            self.assertGreaterEqual(len(matches),4,matches)
            self.assertTrue(all(m['review_required'] for m in matches))

if __name__=='__main__': unittest.main()
