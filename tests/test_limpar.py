"""Limpar levantamento da planta: a contagem da página volta a zero, os desenhos ensinados ficam."""
from contextlib import closing
import sqlite3
import unittest

import plantas
from test_aprender import COM_PONTO
from test_survey import Caso

L, A = plantas.LARGURA, plantas.ALTURA


class LimparTest(Caso):
    def test_clears_survey_and_manual_points_and_keeps_what_was_taught(self):
        arquivo = self.importar('TER.pdf', plantas.planta(COM_PONTO))
        primeiro = self.levantar()
        manual = self.post(f'/files/{arquivo}/marks', dict(page=0, x=450/L, y=300/A, category_id='SDAI-003', status='confirmed')).json
        self.assertTrue(self.post(f"/marks/{manual['id']}/amostra").json['guardada'])
        excluida = next(m for m in self.marcas(arquivo) if m['source'] != 'manual')
        self.mudar(excluida, status='rejected')
        visiveis = len([m for m in self.marcas(arquivo) if m['status'] != 'rejected'])
        r = self.post(f'/files/{arquivo}/clear-marks', dict(page=0))
        self.assertEqual(r.status_code, 200, r.json)
        self.assertEqual((r.json['apagadas'], r.json['total']), (visiveis, visiveis+1))
        self.assertEqual(self.marcas(arquivo), [])
        # O desenho ensinado continua e agora não depende mais do ponto.
        self.assertEqual([(a['category_id'], a['origin']) for a in self.amostras() if a['origin'] == 'marcacao'], [('SDAI-003', 'marcacao')])
        with closing(sqlite3.connect(self.pasta/'quantitativos.sqlite3')) as db:
            self.assertEqual(db.execute("SELECT mark_id FROM symbol_templates WHERE origin='marcacao'").fetchone()[0], None)
        eventos = self.get(f'/projects/{self.projeto}/audit').json
        limpa = next(e for e in eventos if e['action'] == 'plant.clear')
        self.assertIn('zerada', limpa['reason'])
        self.assertEqual(sum(e['action'] == 'mark.delete' and e['reason'] == 'Planta limpa.' for e in eventos), visiveis+1)
        # Desfazer o levantamento antigo não quebra; um novo levantamento conta de novo, com o desenho ensinado.
        self.assertEqual(self.desfazer(primeiro).status_code, 200)
        self.levantar()
        self.assertEqual({round(m['x']*L) for m in self.marcas(arquivo) if m['category_id'] == 'SDAI-003'}, {150, 450, 650})

    def test_refuses_while_a_survey_runs_and_checks_the_page(self):
        arquivo = self.importar('TER.pdf', plantas.planta(COM_PONTO))
        self.assertEqual(self.post(f'/files/{arquivo}/clear-marks', dict(page=3)).status_code, 400)
        with closing(sqlite3.connect(self.pasta/'quantitativos.sqlite3')) as db, db:
            db.execute("INSERT INTO survey_runs(id,project_id,status,scope_json,options_json,state_json,created) VALUES('x',?,'running','{}','{}','{}','2026-01-01')", (self.projeto,))
        r = self.post(f'/files/{arquivo}/clear-marks', dict(page=0))
        self.assertEqual(r.status_code, 409)
        self.assertIn('Espere o levantamento', r.json['error'])


if __name__ == '__main__':
    unittest.main()
