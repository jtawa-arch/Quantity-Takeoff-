import json,sqlite3,tempfile,unittest
from pathlib import Path
from bauen.db import init,connect

ROOT=Path(__file__).resolve().parent.parent
class ReferenceLibraryTests(unittest.TestCase):
    def test_manifest_has_all_images_and_no_training_claim(self):
        manifest=json.loads((ROOT/'bauen/static/reference_library/manifesto.json').read_text(encoding='utf-8'))
        self.assertEqual(32,len(manifest['symbols']))
        self.assertEqual(len({e['id'] for e in manifest['symbols']}),32)
        for e in manifest['symbols']:
            self.assertTrue((ROOT/'bauen/static/reference_library'/e['image']).is_file())
            self.assertFalse(e['training_label'])
            self.assertEqual(e['confidence_status'],'legenda_identificada_revisao_visual_pendente')
    def test_upgrade_preserves_existing_catalog(self):
        with tempfile.TemporaryDirectory() as td:
            db=Path(td)/'demo.sqlite3';init(str(db))
            with connect(str(db)) as cx:
                self.assertTrue(cx.execute("SELECT name FROM catalog WHERE id='TEL-008'").fetchone())
                cx.execute("UPDATE catalog SET name='Meu equipamento' WHERE id='SDAI-001'")
            init(str(db))
            with connect(str(db)) as cx:
                self.assertEqual(cx.execute("SELECT name FROM catalog WHERE id='SDAI-001'").fetchone()[0],'Meu equipamento')
                self.assertEqual(cx.execute('SELECT COUNT(*) FROM marks').fetchone()[0],0)
if __name__=='__main__':unittest.main()
