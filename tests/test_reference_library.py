import json,sqlite3,tempfile,unittest
from pathlib import Path
from bauen.db import init,connect,uid,now
from bauen.survey import references

ROOT=Path(__file__).resolve().parent.parent
PASTA=ROOT/'bauen/referencias'
class ReferenceLibraryTests(unittest.TestCase):
    def test_manifest_has_all_images_and_no_training_claim(self):
        manifest=json.loads((PASTA/'manifesto.json').read_text(encoding='utf-8'))
        self.assertEqual(31,len(manifest['symbols']))
        self.assertEqual(len({e['id'] for e in manifest['symbols']}),31)
        for e in manifest['symbols']:
            self.assertTrue((PASTA/e['image']).is_file())
            self.assertFalse(e['training_label'])
            self.assertEqual(e['confidence_status'],'legenda_identificada_revisao_visual_pendente')
        # As Referências não ficam na página.
        self.assertFalse((ROOT/'bauen/static/reference_library').exists())

    def test_references_are_stored_in_the_database(self):
        with tempfile.TemporaryDirectory() as td:
            db=Path(td)/'demo.sqlite3';init(str(db))
            with connect(str(db)) as cx:
                linhas={r['id']:r for r in cx.execute('SELECT * FROM reference_symbols')}
            self.assertEqual(len(linhas),31)
            self.assertTrue(linhas['SDAI-001']['png'].startswith(b'\x89PNG'))
            self.assertEqual(linhas['SDAI-008']['name'],'Módulo de comando')
            self.assertNotIn('SDAI-009',linhas)
            antes=references.BANCO
            try:
                references.usar(db)
                self.assertEqual(references.imagem('SDAI-001'),linhas['SDAI-001']['png'])
                self.assertIsNone(references.imagem('SDAI-009'))
                self.assertTrue(any(e=='SDAI-008' for e,*_ in references._biblioteca()))
            finally:
                references.BANCO=antes;references._biblioteca.cache_clear()

    def test_relay_module_becomes_the_command_module(self):
        # Banco de uma versão anterior, com o módulo relé em uso: tudo passa para o Módulo de comando.
        with tempfile.TemporaryDirectory() as td:
            db=Path(td)/'demo.sqlite3';init(str(db))
            with connect(str(db)) as cx:
                cx.execute("INSERT INTO catalog VALUES('SDAI-009','SDAI','Módulo relé','#e54848')")
                cx.execute("UPDATE catalog SET name='Módulo de comando de sirenes' WHERE id='SDAI-008'")
                cx.execute("INSERT INTO projects(id,name,created) VALUES('p','Obra',?)",(now(),))
                cx.execute("INSERT INTO files(id,project_id,name,kind,sha256,path,status,metadata,created) VALUES('f','p','a.pdf','pdf','s','x','ready','{}',?)",(now(),))
                for categoria in ('SDAI-008','SDAI-009','SDAI-009'):
                    cx.execute("INSERT INTO marks(id,file_id,page,x,y,category_id,source,source_key,status,attrs,created,updated) VALUES(?,?,0,.5,.5,?,'manual',?,'confirmed','{}',?,?)",
                               (uid(),'f',categoria,uid(),now(),now()))
            init(str(db))
            with connect(str(db)) as cx:
                self.assertIsNone(cx.execute("SELECT 1 FROM catalog WHERE id='SDAI-009'").fetchone())
                self.assertEqual(cx.execute("SELECT name FROM catalog WHERE id='SDAI-008'").fetchone()[0],'Módulo de comando')
                self.assertEqual([r[0] for r in cx.execute('SELECT category_id FROM marks')],['SDAI-008']*3)
                [evento]=cx.execute("SELECT * FROM audit WHERE action='catalog.merge'").fetchall()
                self.assertEqual((evento['project_id'],evento['author']),('p','Sistema'))
            init(str(db))                  # De novo, nada muda.
            with connect(str(db)) as cx:
                self.assertEqual(cx.execute("SELECT COUNT(*) FROM audit WHERE action='catalog.merge'").fetchone()[0],1)

    def test_upgrade_preserves_existing_catalog(self):
        with tempfile.TemporaryDirectory() as td:
            db=Path(td)/'demo.sqlite3';init(str(db))
            with connect(str(db)) as cx:
                self.assertTrue(cx.execute("SELECT name FROM catalog WHERE id='TEL-008'").fetchone())
                cx.execute("UPDATE catalog SET name='Meu equipamento' WHERE id='SDAI-001'")
                cx.execute("UPDATE catalog SET name='Meu módulo' WHERE id='SDAI-008'")
            init(str(db))
            with connect(str(db)) as cx:
                self.assertEqual(cx.execute("SELECT name FROM catalog WHERE id='SDAI-001'").fetchone()[0],'Meu equipamento')
                self.assertEqual(cx.execute("SELECT name FROM catalog WHERE id='SDAI-008'").fetchone()[0],'Meu módulo')
                self.assertEqual(cx.execute('SELECT COUNT(*) FROM marks').fetchone()[0],0)
if __name__=='__main__':unittest.main()
