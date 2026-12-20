"""Pasta de disciplina de cada planta: lida do código do arquivo, trocada pelo menu e preenchida nas versões antigas."""
from contextlib import closing
import io
import json
import sqlite3
import unittest

import plantas
from bauen import disciplines
from bauen.db import init
from test_survey import Caso, H, TERREO


class SugestaoTest(unittest.TestCase):
    def test_reads_the_discipline_from_the_file_code(self):
        self.assertEqual(disciplines.suggest('BC-SDAI-PE-1000-2SS-ED1-SGY-R00.pdf'), 'SDAI')
        self.assertEqual(disciplines.suggest('BC-CFTV-PE-2001-TER.pdf', active=('SDAI', 'CFTV')), 'CFTV')
        self.assertEqual(disciplines.suggest('obra_telecom_terreo.dwg', active=('SDAI', 'TELECOM')), 'TELECOM')
        # Sem código: a única disciplina em uso; com várias, nenhuma.
        self.assertEqual(disciplines.suggest('detalhes.pdf'), 'SDAI')
        self.assertEqual(disciplines.suggest('detalhes.pdf', active=('SDAI', 'CFTV')), '')
        # Palavra que só contém a sigla não conta.
        self.assertEqual(disciplines.suggest('SCADA-TER.pdf', active=('SDAI', 'SCA')), '')

    def test_accepts_only_catalog_disciplines(self):
        self.assertEqual(disciplines.valid('incendio'), 'INCÊNDIO')
        self.assertEqual(disciplines.valid('Sem disciplina'), '')
        with self.assertRaises(ValueError):
            disciplines.valid('Hidráulica')


class PlantaTest(Caso):
    def test_import_menu_and_history(self):
        sdai = self.importar('BC-SDAI-PE-1000-TER-R00.pdf', TERREO)
        outra = self.importar('detalhes.pdf', plantas.planta([('detector', 100, 100)]))
        arquivos = {f['id']: f for f in self.get(f'/projects/{self.projeto}/files').json}
        self.assertEqual((arquivos[sdai]['disciplina'], arquivos[outra]['disciplina']), ('SDAI', 'SDAI'))
        opcoes = self.get(f'/projects/{self.projeto}/floors?file=BC-CFTV-1.pdf').json
        self.assertEqual((opcoes['disciplines'], opcoes['discipline']), (['SDAI'], 'CFTV'))
        # O menu troca a disciplina sem mexer no pavimento, e o Histórico registra.
        r = self.patch(f'/files/{outra}', dict(version=arquivos[outra]['version'], disciplina=''))
        self.assertEqual(r.status_code, 200, r.json)
        self.assertEqual((r.json['disciplina'], r.json['pavimento']), ('', arquivos[outra]['pavimento']))
        r = self.patch(f'/files/{outra}', dict(version=r.json['version'], disciplina='CFTV', pavimento='Térreo'))
        self.assertEqual((r.json['disciplina'], r.json['pavimento']), ('CFTV', 'Térreo'))
        self.assertEqual(self.patch(f'/files/{outra}', dict(version=r.json['version'], disciplina='Hidráulica')).status_code, 400)
        evento = next(e for e in self.get(f'/projects/{self.projeto}/audit').json if e['action'] == 'file.discipline')
        self.assertEqual(json.loads(evento['after_json'])['disciplina'], 'CFTV')
        self.assertEqual(self.get(f'/projects/{self.projeto}/floors').json['disciplines'], ['SDAI', 'CFTV'])

    def test_the_import_form_can_choose_it(self):
        r = self.cliente.post(f'/api/v1/projects/{self.projeto}/files', headers=H,
                              data={'file': (io.BytesIO(TERREO), 'BC-SDAI-1.pdf'), 'disciplina': 'cftv'})
        self.assertEqual(r.status_code, 201, r.json)
        self.assertEqual(self.get(f'/projects/{self.projeto}/files').json[0]['disciplina'], 'CFTV')
        r = self.cliente.post(f'/api/v1/projects/{self.projeto}/files', headers=H,
                              data={'file': (io.BytesIO(plantas.planta([])), 'b.pdf'), 'disciplina': 'xyz'})
        self.assertEqual(r.status_code, 400)

    def test_plants_of_older_versions_get_it_from_the_file_code(self):
        self.importar('BC-SDAI-PE-1000-TER-R00.pdf', TERREO)
        banco = self.pasta/'quantitativos.sqlite3'
        with closing(sqlite3.connect(banco)) as db, db:
            db.execute('ALTER TABLE files DROP COLUMN disciplina')
        init(banco)
        with closing(sqlite3.connect(banco)) as db:
            self.assertEqual(db.execute('SELECT disciplina FROM files').fetchone()[0], 'SDAI')


if __name__ == '__main__':
    unittest.main()
