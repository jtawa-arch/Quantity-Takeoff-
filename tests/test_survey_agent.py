"""Inspetor por agente de IA com um cliente simulado: nada sai deste computador e nada é cobrado."""
import base64
import json
import re
from types import SimpleNamespace as Objeto
import unittest
from unittest.mock import patch

import plantas
from bauen.survey import agent, contracts, stages, validator
from test_survey import PONTOS, TERREO, Caso


class Falso:
    """Cliente com a mesma forma do pacote oficial. ``responder(numero, texto)`` devolve o parecer de cada candidato."""

    def __init__(self, responder=None, **resposta):
        self.responder = responder or (lambda n, texto: dict(equipamento=re.search(r'SDAI-\d+', texto)[0], resultado='valido', confianca=99, motivo='Igual à referência'))
        self.resposta, self.pedidos, self.espera = resposta, [], []
        self.beta = Objeto(messages=self)

    def with_options(self, **opcoes):
        self.espera.append(opcoes['timeout'])
        return self

    def create(self, **pedido):
        self.pedidos.append(pedido)
        blocos = [b for m in pedido['messages'] for b in m['content']]
        perguntas = [b['text'] for b in blocos if b['type'] == 'text' and b['text'].startswith('Candidato ')]
        itens = [dict(candidato=n, **self.responder(n, p)) for n, p in enumerate(perguntas, 1)]
        base = dict(model=pedido['model'], stop_reason='end_turn', content=[Objeto(type='thinking'), Objeto(type='text', text=json.dumps(dict(pareceres=itens)))],
                    usage=Objeto(input_tokens=1000, cache_creation_input_tokens=0, cache_read_input_tokens=0, output_tokens=500, iterations=None))
        return Objeto(**{**base, **self.resposta})


class AgenteTest(Caso):
    def setUp(self):
        super().setUp()
        self.arquivo = self.importar('OBRA-SECRETA-TER.pdf', TERREO)
        self.assertEqual(self.patch(f'/projects/{self.projeto}/settings', dict(validador='claude')).status_code, 200)

    def com(self, cliente):
        with patch.object(agent, '_cliente', lambda: cliente):
            return self.levantar()

    def test_is_off_until_chosen_and_falls_back_when_not_ready(self):
        # Pago: o padrão é a IA grátis do servidor, e o Claude nem aparece para escolher.
        self.assertEqual(self.post('/projects', dict(name='Outro')).json['settings']['validador'], 'servidor')
        self.assertNotIn('claude', [o['chave'] for o in self.get(f'/projects/{self.projeto}/surveys').json['etapas']['validador']])
        with patch.object(agent, 'situacao', lambda: dict(pronto=False, pacote=False, credencial=False)):
            r = self.levantar()
        nota = r['resumo']['etapas']['validador']
        self.assertEqual((nota['pedida'], nota['implementacao'], nota['custo_usd']), ('claude', 'regras', 0))
        self.assertIn('falta instalar o pacote. Inspetor feito por regras.', nota['aviso'])
        self.assertEqual(r['resumo']['total']['confirmados'], 7)
        evento = next(e for e in self.get(f'/projects/{self.projeto}/audit').json if e['action'] == 'survey.validate')
        self.assertEqual((evento['author'], evento['reason']), ('Inspetor (regras)', nota['aviso']))

    def test_judges_each_candidate_and_signs_the_result(self):
        cliente = Falso()
        r = self.com(cliente)
        nota = r['resumo']['etapas']['validador']
        self.assertEqual((r['resumo']['total']['confirmados'], nota['implementacao'], nota['chamadas'], nota['custo_usd']), (7, 'claude', 1, .014))
        self.assertEqual((nota['comparacao']['analisados'], nota['comparacao']['iguais']), (7, 7))
        marca = self.marcas(self.arquivo)[0]['attrs']['survey']
        self.assertEqual((marca['origem'], marca['versao_do_agente']), ('agente claude', agent.VERSAO))
        evento = next(e for e in self.get(f'/projects/{self.projeto}/audit').json if e['action'] == 'survey.validate')
        self.assertEqual(evento['author'], 'Inspetor (agente claude)')
        # O que saiu: recortes pequenos, nomes de equipamento e textos próximos. Nada do projeto nem da prancha inteira.
        pedido = cliente.pedidos[0]
        texto = json.dumps(pedido, ensure_ascii=False)
        self.assertNotIn('OBRA-SECRETA', texto)
        self.assertNotIn('Levantamento', texto)
        imagens = [b for b in pedido['messages'][0]['content'] if b['type'] == 'image']
        self.assertEqual(len(imagens), 4+7)
        self.assertTrue(all(len(base64.b64decode(i['source']['data'])) < 30000 for i in imagens))
        self.assertEqual((pedido['model'], pedido['output_config']['format']['type'], pedido['fallbacks']), ('claude-opus-5-5', 'json_schema', 'default'))
        self.assertFalse({'temperature', 'top_p', 'top_k', 'tool_choice', 'thinking'} & set(pedido))
        # A mesma pergunta não é paga outra vez.
        self.assertEqual(self.com(cliente)['resumo']['etapas']['validador']['chamadas'], 0)
        self.assertEqual(len(cliente.pedidos), 1)

    def test_only_a_complete_identical_drawing_is_protected(self):
        base = dict(metodo='vetor', medidas=dict(fonte='legenda', score=.999, coverage=1., precision=1.))
        mudar = lambda **m: dict(base, medidas=dict(base['medidas'], **m))
        self.assertTrue(validator.identico(base))
        self.assertTrue(validator.identico(mudar(fonte='marcacao')))
        for caso in (mudar(score=.95), mudar(precision=.93), mudar(quase=True), mudar(ausente=True), mudar(fonte='referencia'), dict(base, metodo='imagem')):
            with self.subTest(caso):
                self.assertFalse(validator.identico(caso))

    def test_doubt_rejection_and_another_equipment(self):
        def responder(n, texto):
            atribuido = re.search(r'SDAI-\d+', texto)[0]
            if atribuido == 'SDAI-003':
                return dict(equipamento='nenhum', resultado='rejeitado', confianca=3, motivo='É uma porta')
            if atribuido == 'SDAI-004':
                return dict(equipamento='SDAI-008', resultado='rejeitado', confianca=5, motivo='Quadrado com R')
            if atribuido == 'SDAI-005':
                return dict(equipamento='SDAI-005', resultado='valido', confianca=70, motivo='Parece a central.')
            return dict(equipamento=atribuido, resultado='valido', confianca=97, motivo='Círculo com S')
        r = self.com(Falso(responder))
        marcas = {m['category_id']: m for m in self.marcas(self.arquivo)}
        parecer = {k: (m['status'], m['attrs']['survey']['motivo']) for k, m in marcas.items()}
        # O acionador é idêntico ao da legenda: a rejeição do agente não o tira, vai para a revisão.
        self.assertEqual(parecer['SDAI-003'], ('pending', 'Para a IA, não é este equipamento (É uma porta), mas o desenho é idêntico ao símbolo da legenda (100%). Confira.'))
        self.assertEqual(parecer['SDAI-004'], ('pending', 'Para o agente, é Módulo de comando. Quadrado com R.'))
        self.assertEqual(parecer['SDAI-005'][0], 'pending')
        self.assertEqual(parecer['SDAI-001'][0], 'confirmed')
        self.assertEqual(r['resumo']['etapas']['validador']['comparacao']['diferentes'], 2)

    def test_facts_stay_with_the_rules(self):
        self.post(f'/files/{self.arquivo}/marks', dict(page=0, x=150/1190, y=150/842, category_id='SDAI-001'))
        cliente = Falso()
        r = self.com(cliente)
        self.assertEqual(r['resumo']['total']['ja_marcados'], 1)
        self.assertEqual(sum(b['text'].startswith('Candidato ') for b in cliente.pedidos[0]['messages'][0]['content'] if b['type'] == 'text'), 6)

    def test_any_failure_returns_to_the_rules(self):
        def quebra(n, texto):
            raise RuntimeError('rede')
        casos = ((Falso(stop_reason='refusal', content=[]), 'recusou'), (Falso(stop_reason='max_tokens'), 'cortada'),
                 (Falso(content=[Objeto(type='text', text='{"pareceres":[]}')]), 'fora do formato'), (Falso(content=[]), 'fora do formato'), (Falso(quebra), 'falhou'))
        for cliente, aviso in casos:
            with self.subTest(aviso), self.assertLogs(level='ERROR') if aviso == 'falhou' else patch.object(agent, 'LOTE', 20):
                r = self.com(cliente)
                nota = r['resumo']['etapas']['validador']
                self.assertEqual((nota['implementacao'], r['resumo']['total']['confirmados']), ('regras', 7))
                self.assertIn(aviso, nota['aviso'])
                self.desfazer(r)

    def test_time_and_cost_limits(self):
        cliente = Falso()
        self.patch(f'/projects/{self.projeto}/settings', dict(agente_usd=.05))
        r = self.com(cliente)
        self.assertIn('US$', r['resumo']['etapas']['validador']['aviso'])
        self.assertEqual((cliente.pedidos, r['resumo']['total']['confirmados']), ([], 7))
        limites = contracts.Limites(10, 1., relogio=iter([0., 0., 11.]).__next__)
        limites.confere()
        with self.assertRaises(contracts.LimiteAtingido):
            limites.confere()
        limites = contracts.Limites(10, 1.)
        limites.registra(.9)
        with self.assertRaises(contracts.LimiteAtingido):
            limites.confere(.2)

    def test_cost_uses_the_higher_price_when_another_model_answers(self):
        uso = dict(input_tokens=1_000_000, cache_creation_input_tokens=0, cache_read_input_tokens=0, output_tokens=0)
        self.assertEqual(agent._custo(Objeto(model=agent.MODELO, usage=Objeto(**uso, iterations=None))), 4)
        self.assertEqual(agent._custo(Objeto(model='outro', usage=Objeto(**uso, iterations=None))), 5)

    def test_repeated_blocks_are_asked_once(self):
        arquivo = self.importar('PV1.dxf', plantas.desenho([('ACIONADOR', 20*n, 20) for n in range(1, 8)], {'ACIONADOR': 'quadrado'}))
        cliente = Falso()
        with patch.object(agent, '_cliente', lambda: cliente):
            self.levantar(tipo='planta', arquivo=arquivo, pagina=0)
        conteudo = cliente.pedidos[0]['messages'][0]['content']
        self.assertEqual(sum(b['type'] == 'text' and b['text'].startswith('Candidato ') for b in conteudo), 1)
        self.assertFalse(any(b['type'] == 'image' for b in conteudo if 'Candidato' in str(b)))
        self.assertEqual(self.por_equipamento(arquivo, 'confirmed'), {'SDAI-003': 7})


class AdaptadorTest(unittest.TestCase):
    def test_any_stage_can_be_replaced(self):
        """Uma etapa nova entra por ADAPTADORES; a saída dela passa pelo mesmo contrato."""
        decisao = dict(versao=1, candidato='a', acao='revisar', motivo='Porque sim.', confianca=.5, origem='agente teste', versao_do_agente='1')
        novo = stages.Adaptador('Teste', lambda pareceres, politica, limites: [decisao], '1', True)
        with patch.dict(stages.ADAPTADORES['confirmador'], teste=novo):
            saida, nota = stages.executar('confirmador', 'teste', [], contracts.entrada('politica', limiar=.9), esperados=['a'], limites=contracts.Limites(5, 1))
        self.assertEqual((saida, nota['implementacao'], nota['aviso']), ([decisao], 'teste', None))


if __name__ == '__main__':
    unittest.main()
