"""Marcação à mão vira amostra: o desenho em volta do clique passa a ser procurado no levantamento."""
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest

import plantas
from bauen.sheet import open_sheet
from bauen.survey import aprender
from test_survey import Caso, PONTOS

L, A = plantas.LARGURA, plantas.ALTURA
# Dois acionadores desenhados como círculo com ponto, diferente do quadrado da legenda.
COM_PONTO = PONTOS+[('ponto', 450, 300), ('ponto', 650, 300)]


class CaixaTest(unittest.TestCase):
    def folha(self, pontos):
        pasta = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(pasta.cleanup)
        caminho = Path(pasta.name)/'planta.pdf'
        caminho.write_bytes(plantas.planta(pontos, legenda=()))
        return open_sheet(str(caminho), 0)

    def emPontos(self, caixa):
        return tuple(round(v) for v in (caixa['x']*L, caixa['y']*A, (caixa['x']+caixa['width'])*L, (caixa['y']+caixa['height'])*A))

    def test_finds_the_drawing_around_the_click(self):
        folha = self.folha([('ponto', 450, 300)])
        caixa = aprender.caixa(folha, 452/L, 301/A)          # Clique um pouco fora do centro.
        self.assertEqual(self.emPontos(caixa), (443, 293, 457, 307))

    def test_two_symbols_touching_keep_only_the_clicked_one(self):
        folha = self.folha([('acionador', 450, 300), ('acionador', 450, 314)])
        _, y0, _, y1 = self.emPontos(aprender.caixa(folha, 450/L, 317/A))
        self.assertEqual((y0, y1), (306, 322))
        _, y0, _, y1 = self.emPontos(aprender.caixa(folha, 450/L, 297/A))
        self.assertEqual((y0, y1), (292, 308))

    def test_a_wall_or_an_empty_spot_teaches_nothing(self):
        folha = self.folha([('ponto', 450, 300)])
        self.assertIsNone(aprender.caixa(folha, 80/L, 300/A))
        self.assertIsNone(aprender.caixa(folha, 500/L, 600/A))

    def test_gray_architecture_is_not_a_symbol_when_devices_are_colored(self):
        folha = self.folha(PONTOS+[('ponto', 450, 300), ('pilar', 469, 300), ('pilar', 600, 600)])
        pilar = aprender.caixa(folha, 600/L, 600/A)
        self.assertIsNotNone(pilar)                          # Ele se separa da planta como um símbolo...
        self.assertTrue(aprender.cinza(folha, pilar))         # ...mas é só traço cinza.
        self.assertEqual(aprender.conferir(folha, pilar, 'SDAI-003', [])['motivo'], aprender.CINZA)
        self.assertFalse(aprender.cinza(folha, aprender.caixa(folha, 450/L, 300/A)))
        # Clique no pilar encostado no acionador: vale o símbolo colorido ao lado.
        x0, _, x1, _ = self.emPontos(aprender.perto(folha, 466/L, 300/A))
        self.assertTrue(x0 < 450 < x1, (x0, x1))
        # Planta toda em preto: a cor não diz nada, e o desenho cinza pode ser ensinado.
        preta = self.folha([('pilar', 600, 600)])
        self.assertFalse(aprender.cinza(preta, aprender.caixa(preta, 600/L, 600/A)))


class MarcacaoTest(Caso):
    def marcar(self, arquivo, x, y, equipamento='SDAI-003'):
        r = self.post(f'/files/{arquivo}/marks', dict(page=0, x=x/L, y=y/A, category_id=equipamento, status='confirmed'))
        self.assertEqual(r.status_code, 201, r.json)
        return r.json

    def ensinar(self, marca):
        r = self.post(f"/marks/{marca['id']}/amostra")
        self.assertEqual(r.status_code, 200, r.json)
        return r.json

    def test_a_gray_drawing_learned_before_stays_out_of_the_survey(self):
        arquivo = self.importar('TER.pdf', plantas.planta(COM_PONTO+[('pilar', 600, 600), ('pilar', 800, 600)]))
        caixa = self.get(f'/files/{arquivo}/symbol?page=0&x={600/L}&y={600/A}').json['caixa']
        with closing(sqlite3.connect(self.pasta/'quantitativos.sqlite3')) as db, db:   # Aprendido antes desta regra.
            db.execute("INSERT INTO symbol_templates(id,project_id,file_id,page,category_id,x,y,width,height,created,origin) VALUES('velho',?,?,0,'SDAI-003',?,?,?,?,'2026-01-01','marcacao')",
                       (self.projeto, arquivo, caixa['x'], caixa['y'], caixa['width'], caixa['height']))
        r = self.levantar()
        self.assertFalse([m for m in self.marcas(arquivo) if m['source'] != 'manual' and round(m['y']*A) == 600])
        avisos = [a for p in r['resumo']['plantas'] for a in p.get('avisos', [])]+r['resumo'].get('avisos', [])
        self.assertTrue(any('cinza' in a for a in avisos), avisos)

    def test_a_point_on_a_pillar_teaches_nothing(self):
        arquivo = self.importar('TER.pdf', plantas.planta(COM_PONTO+[('pilar', 600, 600)]))
        r = self.ensinar(self.marcar(arquivo, 600, 600))
        self.assertEqual((r['guardada'], r['motivo']), (False, aprender.CINZA))
        self.assertEqual([a for a in self.amostras() if a['origin'] == aprender.ORIGEM], [])
        caixa = self.get(f'/files/{arquivo}/symbol?page=0&x={600/L}&y={600/A}').json['caixa']
        r = self.post('/catalog', dict(name='Pilar', symbol=dict(file_id=arquivo, page=0, **caixa)))
        self.assertEqual(r.status_code, 400)
        self.assertIn('cinza', r.json['error'])

    def aprendidas(self):
        return [(a['category_id'], a['origin']) for a in self.amostras() if a['origin'] == aprender.ORIGEM]

    def test_a_manual_point_teaches_the_drawing_to_the_next_survey(self):
        arquivo = self.importar('TER.pdf', plantas.planta(COM_PONTO))
        self.levantar()
        self.assertEqual(self.por_equipamento(arquivo, 'confirmed').get('SDAI-003'), 1)   # Só o desenho da legenda.
        r = self.ensinar(self.marcar(arquivo, 450, 300))
        self.assertTrue(r['guardada'], r)
        self.assertEqual(self.aprendidas(), [('SDAI-003', 'marcacao')])
        self.levantar()
        achado = next(m for m in self.marcas(arquivo) if m['source'] != 'manual' and round(m['x']*L) == 650)
        parecer = achado['attrs']['survey']
        self.assertEqual((achado['category_id'], parecer['fonte']), ('SDAI-003', 'marcacao'))
        acoes = [e['action'] for e in self.get(f'/projects/{self.projeto}/audit').json]
        self.assertIn('symbol_template.learn', acoes)

    def test_known_drawings_are_not_saved_twice(self):
        arquivo = self.importar('TER.pdf', plantas.planta(COM_PONTO))
        self.levantar()
        # O acionador da legenda já é procurado: marcar outro igual não guarda nada. (O ponto do
        # levantamento sai antes; com ele, o ponto à mão seria recusado por contar duas vezes.)
        self.mudar(next(m for m in self.marcas(arquivo) if m['category_id'] == 'SDAI-003'), status='rejected')
        r = self.ensinar(self.marcar(arquivo, 153, 503))
        self.assertEqual((r['guardada'], r['motivo']), (False, 'Este desenho já é procurado para este equipamento.'))
        # O mesmo desenho marcado como outro equipamento: o levantamento não saberia qual contar.
        r = self.ensinar(self.marcar(arquivo, 153, 497, 'SDAI-001'))   # Clique no círculo pequeno de dentro.
        self.assertEqual((r['guardada'], r.get('outro')), (False, 'SDAI-003'))
        self.assertIn('Acionador manual', r['motivo'])
        self.assertTrue(self.ensinar(self.marcar(arquivo, 450, 300))['guardada'])
        r = self.ensinar(self.marcar(arquivo, 650, 300))
        self.assertEqual(r['guardada'], False)
        self.assertEqual(self.aprendidas(), [('SDAI-003', 'marcacao')])

    def test_the_sample_follows_its_point(self):
        arquivo = self.importar('TER.pdf', plantas.planta(COM_PONTO))
        marca = self.marcar(arquivo, 450, 300)
        self.assertTrue(self.ensinar(marca)['guardada'])
        self.assertFalse(self.ensinar(marca)['guardada'])        # Um ponto ensina uma vez.
        self.mudar(marca, category_id='SDAI-004')
        self.assertEqual(self.aprendidas(), [('SDAI-004', 'marcacao')])
        marca = next(m for m in self.marcas(arquivo) if m['id'] == marca['id'])
        self.mudar(marca, status='rejected')                     # Excluir o ponto não apaga o que foi ensinado.
        self.assertEqual(self.aprendidas(), [('SDAI-004', 'marcacao')])

    def test_undo_of_the_point_keeps_the_sample(self):
        arquivo = self.importar('TER.pdf', plantas.planta(COM_PONTO))
        marca = self.marcar(arquivo, 450, 300)
        self.ensinar(marca)
        r = self.post(f'/files/{arquivo}/restore-marks', dict(changes=[dict(id=marca['id'], version=marca['version'],
                                                                              expected={'status': 'confirmed'}, values={'status': 'rejected'})]))
        self.assertEqual(r.status_code, 200, r.json)
        self.assertEqual(self.aprendidas(), [('SDAI-003', 'marcacao')])

    def test_a_click_beside_the_symbol_snaps_to_it_and_never_counts_twice(self):
        arquivo = self.importar('TER.pdf', plantas.planta(COM_PONTO))
        marca = self.marcar(arquivo, 461, 291)                   # Clique errado, ao lado do círculo.
        self.assertEqual((round(marca['x']*L), round(marca['y']*A)), (450, 300))
        self.assertTrue(self.ensinar(marca)['guardada'])
        r = self.post(f'/files/{arquivo}/marks', dict(page=0, x=451/L, y=299/A, category_id='SDAI-003', status='confirmed'))
        self.assertEqual((r.status_code, r.json['error']), (409, 'Este símbolo já tem um ponto de Acionador manual.'))
        # Outro equipamento no mesmo símbolo continua possível; longe de qualquer símbolo o ponto fica onde foi clicado.
        self.assertEqual(self.post(f'/files/{arquivo}/marks', dict(page=0, x=451/L, y=299/A, category_id='SDAI-004')).status_code, 201)
        livre = self.marcar(arquivo, 500, 600)
        self.assertEqual((round(livre['x']*L), round(livre['y']*A)), (500, 600))
        self.assertEqual(len([m for m in self.marcas(arquivo) if m['category_id'] == 'SDAI-003' and m['status'] != 'rejected']), 2)

    def test_only_manual_points_on_drawings_teach(self):
        arquivo = self.importar('TER.pdf', plantas.planta(COM_PONTO))
        r = self.ensinar(self.marcar(arquivo, 80, 300))         # Em cima de uma parede.
        self.assertEqual(r['guardada'], False)
        self.assertIn('não se separa', r['motivo'])
        self.levantar()
        automatica = next(m for m in self.marcas(arquivo) if m['source'] != 'manual')
        self.assertIn('Só uma marcação à mão', self.ensinar(automatica)['motivo'])
        self.assertEqual(self.aprendidas(), [])


if __name__ == '__main__':
    unittest.main()
