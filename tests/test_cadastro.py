"""Cadastrar equipamento com o símbolo escolhido na planta: o levantamento já procura os iguais."""
import unittest

import plantas
from test_aprender import COM_PONTO
from test_survey import Caso

L, A = plantas.LARGURA, plantas.ALTURA


class CadastroTest(Caso):
    def simbolo(self, arquivo, x, y):
        r = self.get(f'/files/{arquivo}/symbol?page=0&x={x/L}&y={y/A}')
        self.assertEqual(r.status_code, 200, r.json)
        return r.json['caixa']

    def cadastrar(self, nome, arquivo=None, caixa=None):
        corpo = dict(name=nome, color='#cc3300')
        if caixa:
            corpo['symbol'] = dict(file_id=arquivo, page=0, **caixa)
        return self.post('/catalog', corpo)

    def test_the_survey_looks_for_the_symbol_chosen_for_a_new_equipment(self):
        arquivo = self.importar('TER.pdf', plantas.planta(COM_PONTO))
        caixa = self.simbolo(arquivo, 453, 302)       # Clique ao lado do centro: encaixa no desenho.
        self.assertTrue(caixa['x'] < 450/L < caixa['x']+caixa['width'] and caixa['y'] < 300/A < caixa['y']+caixa['height'], caixa)
        r = self.cadastrar('ACIONADOR PNE', arquivo, caixa)
        self.assertEqual(r.status_code, 201, r.json)
        self.assertTrue(r.json['amostra'])
        novo = r.json['id']
        self.assertEqual(next(c['name'] for c in self.get('/catalog').json if c['id'] == novo), 'Acionador PNE')
        self.assertEqual([(a['category_id'], a['origin']) for a in self.amostras() if a['category_id'] == novo], [(novo, 'amostra')])
        evento = next(e for e in self.get(f'/projects/{self.projeto}/audit').json if e['action'] == 'catalog.create')
        self.assertEqual(evento['entity_id'], novo)
        self.levantar()
        achados = {round(m['x']*L) for m in self.marcas(arquivo) if m['category_id'] == novo and m['status'] != 'rejected'}
        self.assertEqual(achados, {450, 650})

    def test_the_drawing_of_another_equipment_or_a_blank_box_is_refused(self):
        arquivo = self.importar('TER.pdf', plantas.planta(COM_PONTO))
        self.assertEqual(self.cadastrar('Acionador PNE', arquivo, self.simbolo(arquivo, 450, 300)).status_code, 201)
        r = self.cadastrar('Outro acionador', arquivo, self.simbolo(arquivo, 650, 300))
        self.assertEqual(r.status_code, 409, r.json)
        self.assertIn('Este símbolo já é de Acionador PNE', r.json['error'])
        self.assertNotIn('Outro acionador', [c['name'] for c in self.get('/catalog').json])
        # Ponto vazio: nenhum símbolo; retângulo em branco ou fora da página não serve.
        self.assertIsNone(self.simbolo(arquivo, 1000, 700))
        branco = dict(x=900/L, y=650/A, width=20/L, height=20/A)
        self.assertEqual(self.cadastrar('Em branco', arquivo, branco).status_code, 400)
        fora = dict(x=.99, y=.5, width=.05, height=.01)
        self.assertEqual(self.cadastrar('Fora', arquivo, fora).status_code, 400)
        # Sem símbolo, como antes.
        r = self.cadastrar('Sem desenho')
        self.assertEqual((r.status_code, r.json['amostra']), (201, False))


if __name__ == '__main__':
    unittest.main()
