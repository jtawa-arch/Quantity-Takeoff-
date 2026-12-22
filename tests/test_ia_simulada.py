"""IA simulada: o fluxo inteiro da IA sem internet, sem ativação e sem custo."""
import unittest
from unittest.mock import patch

import plantas
from bauen import db, servidor
from bauen.survey import ia_simulada, legenda_ia, names, servidor_ia, stages
from test_survey import PONTOS, TERREO, Caso
from test_survey_servidor import ServidorFalso

RENOMEADO = 'FUMAÇA ÓPTICO ENDEREÇÁVEL'        # O detector com um nome que as regras não ligam ao catálogo.
CATALOGO = {r[0]: r[2] for r in db.CATALOG}


def sem_rede(*_):
    raise AssertionError('A IA simulada não pode chamar o servidor.')


class RespostasTest(unittest.TestCase):
    def test_legend_suggestion_by_name_or_none(self):
        itens = [dict(texto=t) for t in (RENOMEADO, 'SENSOR DE FUMAÇA S1', 'CAIXA DE PASSAGEM')]
        resposta = ia_simulada.legenda(itens, CATALOGO)
        self.assertEqual([(i['item'], i['equipamento']) for i in resposta['itens']], [(1, 'SDAI-001'), (2, 'SDAI-001'), (3, 'nenhum')])
        self.assertEqual([i['confianca'] for i in resposta['itens']], [72, 95, 30])
        self.assertTrue(all(i['motivo'].startswith('IA simulada') for i in resposta['itens']))
        self.assertEqual(resposta['uso'], dict(modelo='IA simulada', custo_usd=0))

    def test_options_list_it_ready_without_activation(self):
        self.assertFalse(servidor.ativado())
        opcoes = stages.opcoes()
        for etapa in ('validador', 'leitor'):
            item = next(o for o in opcoes[etapa] if o['chave'] == 'simulada')
            self.assertEqual((item['rotulo'], item['agente'], item['pronto'], item['falta']), ('IA simulada (teste)', True, True, None))
        self.assertEqual([o['chave'] for o in opcoes['contador']], ['regras'])


class InspetorSimuladoTest(Caso):
    def setUp(self):
        super().setUp()
        self.arquivo = self.importar('OBRA-TER.pdf', TERREO)

    def test_same_result_as_the_rules_marked_as_simulated(self):
        regras = self.levantar()['resumo']['total']
        self.desfazer(self.levantar())
        self.assertEqual(self.patch(f'/projects/{self.projeto}/settings', dict(validador='simulada')).json['validador'], 'simulada')
        with patch.object(servidor, 'ia', sem_rede):
            r = self.levantar()
        nota = r['resumo']['etapas']['validador']
        self.assertEqual((nota['pedida'], nota['implementacao'], nota['aviso'], nota['custo_usd']), ('simulada', 'simulada', None, 0))
        self.assertGreaterEqual(nota['chamadas'], 1)
        self.assertEqual(nota['versao'], ia_simulada.VERSAO_VALIDADOR)
        self.assertEqual(nota['comparacao']['modelos'], ['IA simulada'])
        self.assertEqual(nota['comparacao']['diferentes'], 0)
        self.assertEqual({k: r['resumo']['total'][k] for k in ('confirmados', 'revisar', 'rejeitados')},
                         {k: regras[k] for k in ('confirmados', 'revisar', 'rejeitados')})
        marca = self.marcas(self.arquivo)[0]['attrs']['survey']
        self.assertEqual((marca['origem'], marca['versao_do_agente']), (ia_simulada.NOME, ia_simulada.VERSAO_VALIDADOR))
        self.assertTrue(marca['motivo'].startswith('IA simulada'))
        # Não conta como uso da IA do servidor.
        self.assertEqual(self.get('/ia').json['uso']['chamadas'], 0)

    def test_its_answers_are_not_reused_by_the_server(self):
        self.patch(f'/projects/{self.projeto}/settings', dict(validador='simulada'))
        self.desfazer(self.levantar())
        cofre = servidor.CofreMemoria()
        cofre.gravar(dict(token='qto_'+'a'*43, nome='PC-TESTE'))
        self.patch(f'/projects/{self.projeto}/settings', dict(validador='servidor'))
        falso = ServidorFalso()
        with patch.object(servidor, '_cofre', cofre), patch.object(servidor, 'ia', falso):
            r = self.levantar()
        self.assertEqual(r['resumo']['etapas']['validador']['implementacao'], 'servidor')
        self.assertEqual(len(falso.pedidos), 1)
        self.assertEqual(self.marcas(self.arquivo)[0]['attrs']['survey']['origem'], servidor_ia.NOME)


class LeitorSimuladoTest(Caso):
    def setUp(self):
        super().setUp()
        with patch.dict(plantas.NOMES, detector=RENOMEADO):
            self.arquivo = self.importar('OBRA-TER.pdf', plantas.planta(PONTOS))
        self.patch(f'/projects/{self.projeto}/settings', dict(validador='regras', leitor='simulada'))

    def test_proposal_waits_for_approval(self):
        self.assertIsNone(names.da_legenda(RENOMEADO, [dict(id=k, name=v) for k, v in CATALOGO.items()]))
        with patch.object(servidor, 'ia', sem_rede):
            r = self.levantar()
        nota = r['resumo']['etapas']['leitor']
        self.assertEqual((nota['pedida'], nota['implementacao'], nota['aviso'], nota['custo_usd'], nota['versao']),
                         ('simulada', 'simulada', None, 0, ia_simulada.VERSAO_LEGENDA))
        self.assertEqual([(l['texto'], l['equipamento'], l['sugerida']) for l in nota['pendentes']], [(RENOMEADO, 'SDAI-001', False)])
        self.assertNotIn('SDAI-001', self.por_equipamento(self.arquivo, 'confirmed'))
        self.assertEqual(stages.LEITORES['simulada'].versao, ia_simulada.VERSAO_LEGENDA)
        self.assertNotEqual(ia_simulada.VERSAO_LEGENDA, legenda_ia.VERSAO)


if __name__ == '__main__':
    unittest.main()
