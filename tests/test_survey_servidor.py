"""Inspetor pela IA do servidor, com o servidor simulado: nada sai deste computador."""
import base64
import io
import json
import re
import unittest
from unittest.mock import patch

from PIL import Image

from bauen import servidor
from bauen.survey import servidor_ia, stages
from test_survey import TERREO, Caso


class ServidorFalso:
    """Faz o papel da função `ia`. ``responder(etapa, n, texto)`` devolve o parecer de cada candidato."""

    def __init__(self, responder=None, recusa=None, aviso=None):
        self.responder = responder or (lambda etapa, n, texto: dict(equipamento=re.search(r'SDAI-\d+', texto)[0], resultado='valido', confianca=99, motivo='Igual à referência'))
        self.recusa, self.aviso, self.pedidos = recusa, aviso, []

    def __call__(self, corpo, segundos):
        self.pedidos.append(json.loads(json.dumps(corpo)))
        if self.recusa:
            raise self.recusa
        etapa = corpo['etapa']
        pareceres = [dict(candidato=n, **self.responder(etapa, n, c['texto'])) for n, c in enumerate(corpo['candidatos'], 1)]
        modelo = 'gemini-3.6-flash' if etapa == 'validador_revisao' else 'gemini-3.5-flash-lite'
        return dict(ok=True, etapa=etapa, pareceres=pareceres, aviso=self.aviso, uso=dict(modelo=modelo, custo_usd=0), situacao={})


class InspetorServidorTest(Caso):
    def setUp(self):
        super().setUp()
        self.arquivo = self.importar('OBRA-SECRETA-TER.pdf', TERREO)
        self.assertEqual(self.patch(f'/projects/{self.projeto}/settings', dict(validador='servidor')).status_code, 200)
        self.cofre = servidor.CofreMemoria()
        self.cofre.gravar(dict(token='qto_'+'a'*43, nome='PC-TESTE'))
        trocas = [patch.object(servidor, '_cofre', self.cofre)]
        for t in trocas:
            t.start()
            self.addCleanup(t.stop)

    def com(self, falso, **escopo):
        with patch.object(servidor, 'ia', falso):
            return self.levantar(**escopo)

    def test_judges_each_candidate_through_the_server(self):
        falso = ServidorFalso()
        r = self.com(falso)
        nota = r['resumo']['etapas']['validador']
        self.assertEqual((r['resumo']['total']['confirmados'], nota['implementacao'], nota['chamadas'], nota['custo_usd']), (7, 'servidor', 1, 0))
        self.assertEqual(nota['comparacao']['modelos'], ['gemini-3.5-flash-lite'])
        marca = self.marcas(self.arquivo)[0]['attrs']['survey']
        self.assertEqual((marca['origem'], marca['versao_do_agente']), ('agente servidor', servidor_ia.VERSAO))
        # O pedido leva só dados: lista de equipamentos, referências e candidatos. Sem prompt, sem nome do projeto.
        pedido = falso.pedidos[0]
        self.assertEqual(set(pedido), {'etapa', 'equipamentos', 'referencias', 'candidatos'})
        self.assertEqual(pedido['etapa'], 'validador')
        texto = json.dumps(pedido, ensure_ascii=False)
        self.assertNotIn('OBRA-SECRETA', texto)
        self.assertNotIn('Levantamento', texto)
        self.assertEqual(len(pedido['candidatos']), 7)
        self.assertTrue(all(c['texto'].startswith('Equipamento atribuído: SDAI-') for c in pedido['candidatos']))
        imagens = [i['imagem'] for i in pedido['referencias']+pedido['candidatos'] if 'imagem' in i]
        self.assertEqual(len(imagens), 4+7)
        self.assertTrue(all(base64.b64decode(i).startswith(b'\x89PNG') and len(base64.b64decode(i)) < 400*1024 for i in imagens))
        # Cada recorte de candidato tem o círculo verde em volta do ponto exato; as referências, não.
        verde = lambda i: (0, 170, 0) in {cor for _, cor in Image.open(io.BytesIO(base64.b64decode(i))).convert('RGB').getcolors(1 << 20)}
        self.assertTrue(all(verde(c['imagem']) for c in pedido['candidatos']))
        self.assertFalse(any(verde(r['imagem']) for r in pedido['referencias']))
        self.assertTrue(all(re.fullmatch(r'[A-Za-z0-9._#-]{1,40}', e) for e in pedido['equipamentos']))
        # A mesma pergunta não vai outra vez.
        self.assertEqual(self.com(falso)['resumo']['etapas']['validador']['chamadas'], 0)
        self.assertEqual(len(falso.pedidos), 1)

    def test_doubtful_ones_go_to_the_review(self):
        def responder(etapa, n, texto):
            atribuido = re.search(r'SDAI-\d+', texto)[0]
            if atribuido == 'SDAI-003' and etapa == 'validador':
                return dict(equipamento='SDAI-003', resultado='suspeito', confianca=40, motivo='Coberto por uma cota')
            if atribuido == 'SDAI-003':
                return dict(equipamento='nenhum', resultado='rejeitado', confianca=2, motivo='É uma porta')
            return dict(equipamento=atribuido, resultado='valido', confianca=95, motivo='Círculo com S')
        falso = ServidorFalso(responder)
        r = self.com(falso)
        self.assertEqual([p['etapa'] for p in falso.pedidos], ['validador', 'validador_revisao'])
        self.assertEqual(len(falso.pedidos[1]['candidatos']), 1)
        nota = r['resumo']['etapas']['validador']
        self.assertEqual(nota['comparacao']['revisao'], dict(pedidos=1, feitos=1))
        self.assertEqual(nota['comparacao']['modelos'], ['gemini-3.5-flash-lite', 'gemini-3.6-flash'])
        # O desenho é idêntico ao da legenda: mesmo com as duas IAs dizendo que não, ele vai para a revisão do projetista.
        marcas = {m['category_id']: m for m in self.marcas(self.arquivo)}
        self.assertEqual(marcas['SDAI-003']['status'], 'pending')
        self.assertEqual(marcas['SDAI-003']['attrs']['survey']['motivo'],
                         'Para a IA, não é este equipamento (É uma porta), mas o desenho é idêntico ao símbolo da legenda (100%). Confira.')
        # Já revisado: na próxima vez não vai nem para a primeira etapa nem para a revisão.
        self.desfazer(r)
        self.com(falso)
        self.assertEqual(len(falso.pedidos), 2)

    def test_an_identical_drawing_rejected_with_confidence_gets_a_second_look(self):
        # O caso real: a IA rápida disse, com certeza, que o detector idêntico ao da legenda não é equipamento nenhum.
        def responder(etapa, n, texto):
            atribuido = re.search(r'SDAI-\d+', texto)[0]
            if atribuido == 'SDAI-001' and etapa == 'validador':
                return dict(equipamento='nenhum', resultado='rejeitado', confianca=99, motivo='O desenho não corresponde a nenhum equipamento da lista')
            return dict(equipamento=atribuido, resultado='valido', confianca=97, motivo='Igual à referência')
        falso = ServidorFalso(responder)
        r = self.com(falso)
        self.assertEqual([p['etapa'] for p in falso.pedidos], ['validador', 'validador_revisao'])
        self.assertEqual(len(falso.pedidos[1]['candidatos']), 4)
        self.assertEqual(self.por_equipamento(self.arquivo, 'confirmed').get('SDAI-001'), 4)
        self.assertEqual(r['andamento']['etapas']['validador']['resultados']['rejeitado'], 0)

    def test_a_failed_review_keeps_the_first_opinion(self):
        def responder(etapa, n, texto):
            if etapa == 'validador_revisao':
                raise servidor.Recusa(502, 'servico_ocupado', 'Ocupado.')
            atribuido = re.search(r'SDAI-\d+', texto)[0]
            return dict(equipamento=atribuido, resultado='suspeito' if atribuido == 'SDAI-001' else 'valido', confianca=50 if atribuido == 'SDAI-001' else 96, motivo='Visto')
        r = self.com(ServidorFalso(responder))
        nota = r['resumo']['etapas']['validador']
        self.assertEqual(nota['implementacao'], 'servidor')
        self.assertIn('sobrecarregada', nota['comparacao']['revisao']['aviso'])
        self.assertNotIn('SDAI-001', self.por_equipamento(self.arquivo, 'confirmed'))
        self.assertTrue(self.por_equipamento(self.arquivo, 'pending')['SDAI-001'])

    def test_refusals_return_to_the_rules_with_a_clear_warning(self):
        casos = ((servidor.Recusa(403, 'desativado', 'Desativado.'), 'foi desativado para este computador pelo administrador'),
                 (servidor.Recusa(0, 'sem_conexao', 'Sem conexão.'), 'ficou sem conexão com o servidor'),
                 (servidor.Recusa(429, 'limite_diario', 'Limite.'), 'limite diário'),
                 (servidor.Recusa(502, 'servico_ocupado', 'Ocupado.'), 'sobrecarregada'),
                 (servidor.Recusa(503, 'indisponivel', 'Fora.'), 'fora do ar'))
        for recusa, aviso in casos:
            with self.subTest(aviso):
                r = self.com(ServidorFalso(recusa=recusa))
                nota = r['resumo']['etapas']['validador']
                self.assertEqual((nota['implementacao'], r['resumo']['total']['confirmados']), ('regras', 7))
                self.assertRegex(nota['aviso'], rf'^Agente de IA \(servidor\) .*{aviso}.*\. Inspetor feito por regras\.$')
                self.desfazer(r)

    def test_without_activation_it_does_not_call_and_says_why(self):
        self.cofre.apagar()
        falso = ServidorFalso()
        r = self.com(falso)
        self.assertEqual(falso.pedidos, [])
        self.assertIn('não está ativado neste computador', r['resumo']['etapas']['validador']['aviso'])
        opcao = next(o for o in stages.opcoes()['validador'] if o['chave'] == 'servidor')
        self.assertEqual((opcao['agente'], opcao['pronto']), (True, False))
        self.assertIn('IA e ativação', opcao['falta'])

    def test_server_warning_is_shown(self):
        r = self.com(ServidorFalso(aviso='Parte da resposta da IA veio fora do formato e foi marcada como suspeita.'))
        self.assertEqual(r['resumo']['etapas']['validador']['comparacao']['avisos'], ['Parte da resposta da IA veio fora do formato e foi marcada como suspeita.'])

    def test_more_than_one_lot(self):
        falso = ServidorFalso()
        with patch.object(servidor_ia, 'LOTE', 3):
            r = self.com(falso)
        self.assertEqual([len(p['candidatos']) for p in falso.pedidos], [3, 3, 1])
        self.assertEqual(r['resumo']['etapas']['validador']['chamadas'], 3)
        self.assertEqual(r['resumo']['total']['confirmados'], 7)

    def test_answers_out_of_the_list_fall_back(self):
        r = self.com(ServidorFalso(lambda etapa, n, texto: dict(equipamento='XPTO', resultado='valido', confianca=90, motivo='?')))
        nota = r['resumo']['etapas']['validador']
        self.assertEqual(nota['implementacao'], 'regras')
        self.assertIn('fora do formato combinado', nota['aviso'])


if __name__ == '__main__':
    unittest.main()
