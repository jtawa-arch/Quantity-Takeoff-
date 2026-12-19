"""Leitor de legenda pela IA do servidor, com o servidor simulado: nada sai deste computador."""
import base64
import json
import unittest
from unittest.mock import patch

import plantas
from bauen import servidor
from bauen.survey import legenda_ia, names, stages
from test_survey import PONTOS, Caso

ESTRANHO = 'SENSOR PONTUAL TIPO S1'           # O detector, com um nome que as regras não reconhecem.


def prancha():
    with patch.dict(plantas.NOMES, detector=ESTRANHO):
        return plantas.planta(PONTOS)


class LegendaFalsa:
    """Faz o papel da função `ia` na etapa legenda. ``responder(texto)`` devolve o equipamento e a confiança."""

    def __init__(self, responder=None, recusa=None):
        self.responder = responder or (lambda texto: ('SDAI-001', 95) if 'SENSOR' in texto else ('nenhum', 90))
        self.recusa, self.pedidos = recusa, []

    def __call__(self, corpo, segundos):
        self.pedidos.append(json.loads(json.dumps(corpo)))
        if self.recusa:
            raise self.recusa
        assert corpo['etapa'] == 'legenda'
        itens = []
        for n, item in enumerate(corpo['itens'], 1):
            equipamento, confianca = self.responder(item['texto'])
            itens.append(dict(item=n, equipamento=equipamento, confianca=confianca, motivo='Visto na legenda'))
        return dict(ok=True, etapa='legenda', itens=itens, aviso=None, uso=dict(modelo='gemini-3.6-flash', custo_usd=0), situacao={})


class LeitorTest(Caso):
    def setUp(self):
        super().setUp()
        self.arquivo = self.importar('OBRA-SECRETA-TER.pdf', prancha())
        self.cofre = servidor.CofreMemoria()
        self.cofre.gravar(dict(token='qto_'+'a'*43, nome='PC-TESTE'))
        troca = patch.object(servidor, '_cofre', self.cofre)
        troca.start()
        self.addCleanup(troca.stop)

    def com(self, falso):
        with patch.object(servidor, 'ia', falso):
            return self.levantar()

    def test_rules_alone_miss_the_renamed_line(self):
        catalogo = [dict(id='SDAI-001', name='Detector de fumaça')]
        self.assertIsNone(names.equipamento(ESTRANHO, catalogo))
        r = self.levantar()
        self.assertEqual(r['resumo']['biblioteca']['legenda'], 3)          # Só acionador, avisador e central.
        self.assertNotIn('leitor', r['resumo']['etapas'])
        self.assertNotIn('SDAI-001', self.por_equipamento(self.arquivo, 'confirmed'))

    def test_ai_links_the_line_and_its_symbol_is_used(self):
        self.assertEqual(self.patch(f'/projects/{self.projeto}/settings', dict(leitor='servidor')).json['leitor'], 'servidor')
        falso = LegendaFalsa()
        r = self.com(falso)
        nota = r['resumo']['etapas']['leitor']
        self.assertEqual((nota['pedida'], nota['implementacao'], nota['aviso'], nota['chamadas'], nota['custo_usd']), ('servidor', 'servidor', None, 1, 0))
        self.assertEqual([(l['texto'], l['equipamento']) for l in nota['ligados']], [(ESTRANHO, 'SDAI-001')])
        self.assertEqual(self.por_equipamento(self.arquivo, 'confirmed').get('SDAI-001'), 4)
        self.assertNotIn(ESTRANHO, r['resumo']['sem_catalogo'])
        # Foi só a linha que as regras não ligaram: texto, recorte do símbolo e a lista de equipamentos.
        pedido = falso.pedidos[0]
        self.assertEqual(set(pedido), {'etapa', 'equipamentos', 'itens'})
        self.assertEqual([i['texto'] for i in pedido['itens']], [ESTRANHO])
        self.assertTrue(base64.b64decode(pedido['itens'][0]['imagem']).startswith(b'\x89PNG'))
        self.assertNotIn('OBRA-SECRETA', json.dumps(pedido, ensure_ascii=False))
        # Na próxima vez a resposta vem do cache.
        self.desfazer(r)
        self.assertEqual(self.com(falso)['resumo']['etapas']['leitor']['chamadas'], 0)
        self.assertEqual(len(falso.pedidos), 1)
        # A chamada conta no uso do mês da tela IA e ativação.
        self.assertEqual(self.get('/ia').json['uso']['chamadas'], 1)

    def test_low_confidence_is_only_a_suggestion(self):
        self.patch(f'/projects/{self.projeto}/settings', dict(leitor='servidor'))
        r = self.com(LegendaFalsa(lambda texto: ('SDAI-001', 55)))
        nota = r['resumo']['etapas']['leitor']
        self.assertEqual((nota['ligados'], [l['equipamento'] for l in nota['sugestoes']]), ([], ['SDAI-001']))
        self.assertNotIn('SDAI-001', self.por_equipamento(self.arquivo, 'confirmed'))

    def test_failures_keep_the_rules_and_say_why(self):
        self.patch(f'/projects/{self.projeto}/settings', dict(leitor='servidor'))
        casos = ((LegendaFalsa(recusa=servidor.Recusa(0, 'sem_conexao', 'x')), 'ficou sem conexão com o servidor'),
                 (LegendaFalsa(recusa=servidor.Recusa(403, 'desativado', 'x')), 'foi desativado para este computador'),
                 (LegendaFalsa(lambda texto: ('XPTO', 99)), 'respondeu fora do formato combinado'))
        for falso, aviso in casos:
            with self.subTest(aviso):
                r = self.com(falso)
                nota = r['resumo']['etapas']['leitor']
                self.assertEqual(nota['implementacao'], 'regras')
                self.assertRegex(nota['aviso'], rf'^Agente de IA \(servidor\) {aviso}.*\. Leitor de legenda feito por regras\.$')
                self.assertEqual(r['estado'], 'completed')
                self.desfazer(r)
        self.cofre.apagar()
        r = self.com(LegendaFalsa())
        self.assertIn('não está ativado', r['resumo']['etapas']['leitor']['aviso'])

    def test_setting_and_options(self):
        self.assertEqual(self.get(f'/projects/{self.projeto}/settings').json['leitor'], 'regras')
        self.assertEqual(self.patch(f'/projects/{self.projeto}/settings', dict(leitor='claude')).status_code, 400)
        opcoes = self.get(f'/projects/{self.projeto}/surveys').json['etapas']['leitor']
        self.assertEqual([o['chave'] for o in opcoes], ['regras', 'servidor'])
        self.assertEqual(stages.LEITORES['servidor'].versao, legenda_ia.VERSAO)


if __name__ == '__main__':
    unittest.main()
