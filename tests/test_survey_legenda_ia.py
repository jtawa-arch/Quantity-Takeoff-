"""Leitor de legenda pela IA do servidor, com o servidor simulado: nada sai deste computador."""
import base64
from contextlib import closing
import sqlite3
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
        self.patch(f'/projects/{self.projeto}/settings', dict(validador='regras'))   # Aqui só a legenda vai ao servidor.

    def com(self, falso):
        with patch.object(servidor, 'ia', falso):
            return self.levantar()

    def test_rules_alone_miss_the_renamed_line(self):
        catalogo = [dict(id='SDAI-001', name='Detector de fumaça')]
        self.assertIsNone(names.equipamento(ESTRANHO, catalogo))
        self.patch(f'/projects/{self.projeto}/settings', dict(leitor='regras'))
        r = self.levantar()
        self.assertEqual(r['resumo']['biblioteca']['legenda'], 3)          # Só acionador, avisador e central.
        self.assertNotIn('leitor', r['resumo']['etapas'])
        self.assertNotIn('SDAI-001', self.por_equipamento(self.arquivo, 'confirmed'))

    def decidir(self, *itens):
        r = self.post(f'/projects/{self.projeto}/legend-links', dict(itens=[dict(texto=t, equipamento=e) for t, e in itens]))
        self.assertEqual(r.status_code, 200, r.json)
        return r.json

    def test_ai_proposal_waits_for_approval(self):
        self.assertEqual(self.patch(f'/projects/{self.projeto}/settings', dict(leitor='servidor')).json['leitor'], 'servidor')
        falso = LegendaFalsa()
        r = self.com(falso)
        nota = r['resumo']['etapas']['leitor']
        self.assertEqual((nota['pedida'], nota['implementacao'], nota['aviso'], nota['chamadas'], nota['custo_usd']), ('servidor', 'servidor', None, 1, 0))
        # A proposta fica no resumo, com o recorte para a tela, e não é usada antes da aprovação.
        self.assertEqual([(l['texto'], l['equipamento'], l['sugerida']) for l in nota['pendentes']], [(ESTRANHO, 'SDAI-001', True)])
        self.assertEqual((nota['pendentes'][0]['arquivo'], nota['pendentes'][0]['pagina']), (self.arquivo, 0))
        self.assertEqual(set(nota['pendentes'][0]['caixa']), {'x', 'y', 'width', 'height'})
        self.assertEqual(nota['aprovadas'], [])
        self.assertEqual(r['resumo']['biblioteca']['legenda'], 3)
        self.assertNotIn('SDAI-001', self.por_equipamento(self.arquivo, 'confirmed'))
        # Foi só a linha que as regras não ligaram: texto, recorte do símbolo e a lista de equipamentos.
        pedido = falso.pedidos[0]
        self.assertEqual(set(pedido), {'etapa', 'equipamentos', 'itens'})
        self.assertEqual([i['texto'] for i in pedido['itens']], [ESTRANHO])
        self.assertTrue(base64.b64decode(pedido['itens'][0]['imagem']).startswith(b'\x89PNG'))
        self.assertNotIn('OBRA-SECRETA', json.dumps(pedido, ensure_ascii=False))
        self.assertEqual(self.get('/ia').json['uso']['chamadas'], 1)
        # Aprovada, a linha vale no próximo levantamento e não volta para a IA.
        self.desfazer(r)
        feito = self.decidir((ESTRANHO.lower(), 'SDAI-001'))
        self.assertEqual((feito['mudou'], [(l['texto'], l['equipamento']) for l in feito['linhas']]), (1, [(ESTRANHO.lower(), 'SDAI-001')]))
        r = self.com(falso)
        nota = r['resumo']['etapas']['leitor']
        self.assertEqual((nota['chamadas'], nota['pendentes']), (0, []))
        self.assertEqual([(l['texto'], l['equipamento']) for l in nota['aprovadas']], [(ESTRANHO, 'SDAI-001')])
        self.assertEqual(len(falso.pedidos), 1)
        self.assertEqual(r['resumo']['biblioteca']['legenda'], 4)
        self.assertEqual(self.por_equipamento(self.arquivo, 'confirmed').get('SDAI-001'), 4)
        # Também vale sem IA: a decisão é do usuário.
        self.desfazer(r)
        self.patch(f'/projects/{self.projeto}/settings', dict(leitor='regras'))
        r = self.levantar()
        self.assertEqual(r['resumo']['etapas']['leitor']['pedida'], 'regras')
        self.assertEqual(len(r['resumo']['etapas']['leitor']['aprovadas']), 1)
        self.assertEqual(self.por_equipamento(self.arquivo, 'confirmed').get('SDAI-001'), 4)
        # A aprovação está no Histórico, com o autor.
        eventos = [e for e in self.get(f'/projects/{self.projeto}/audit').json if e['action'] == 'legend.decide']
        self.assertEqual([(e['author'], json.loads(e['after_json'])['equipamento']) for e in eventos], [('Usuário', 'SDAI-001')])

    def test_refused_line_is_left_out_and_forgotten_line_returns(self):
        self.patch(f'/projects/{self.projeto}/settings', dict(leitor='servidor'))
        self.decidir((ESTRANHO, None))
        falso = LegendaFalsa()
        r = self.com(falso)
        nota = r['resumo']['etapas']['leitor']
        self.assertEqual((falso.pedidos, nota['pendentes'], nota['aprovadas']), ([], [], []))
        self.assertNotIn(ESTRANHO, r['resumo']['sem_catalogo'])
        self.assertNotIn('SDAI-001', self.por_equipamento(self.arquivo, 'confirmed'))
        # Retirada a decisão, a linha volta a esperar aprovação.
        self.desfazer(r)
        self.assertEqual(self.decidir((ESTRANHO, 'esquecer'))['linhas'], [])
        self.assertEqual(self.decidir((ESTRANHO, 'esquecer'))['mudou'], 0)
        nota = self.com(falso)['resumo']['etapas']['leitor']
        self.assertEqual([l['texto'] for l in nota['pendentes']], [ESTRANHO])

    def test_low_confidence_is_not_preselected(self):
        self.patch(f'/projects/{self.projeto}/settings', dict(leitor='servidor'))
        r = self.com(LegendaFalsa(lambda texto: ('SDAI-001', 55)))
        nota = r['resumo']['etapas']['leitor']
        self.assertEqual([(l['equipamento'], l['confianca'], l['sugerida']) for l in nota['pendentes']], [('SDAI-001', .55, False)])
        self.assertNotIn('SDAI-001', self.por_equipamento(self.arquivo, 'confirmed'))

    def test_device_name_leaves_out_the_installation(self):
        for texto, nome in (('- DETECTOR MULTICRITÉRIO INSTALADO NA LAJE EM CAIXA OCTOGONAL DIM.: 4" OU NO FORRO COM FIXAÇÃO DIRETA.', 'DETECTOR MULTICRITÉRIO'),
                            ('- MÓDULO MONITOR INSTALADO EM CAIXA DE PASSAGEM METÁLICA DE SOBREPOR DIM.: 200 X 200 X 100 MM', 'MÓDULO MONITOR'),
                            ('SIRENE AUDIOVISUAL A 2,20 M DO PISO', 'SIRENE AUDIOVISUAL'), ('ACIONADOR MANUAL H=1,20M', 'ACIONADOR MANUAL'),
                            ('PAINEL REPETIDOR (PR)', 'PAINEL REPETIDOR'), ('DOOR HOLDER - ELETROÍMÃ', 'DOOR HOLDER'),
                            ('MÓDULO DE COMANDO PARA SIRENES', 'MÓDULO DE COMANDO PARA SIRENES'), ('DETECTOR DE GÁS', 'DETECTOR DE GÁS'),
                            ('FONTE AUXILIAR 24 VDC', 'FONTE AUXILIAR 24 VDC'), ('   ', '')):
            with self.subTest(texto):
                self.assertEqual(legenda_ia.dispositivo(texto), nome)
        # "EQUIPAMENTO COMANDADO", na instalação, parecia um módulo de comando; pelo nome do dispositivo, a linha é reconhecida.
        catalogo = [dict(id='SDAI-010', name='Módulo monitor'), dict(id='SDAI-004', name='Avisador sonoro e visual')]
        monitor = '- MÓDULO MONITOR INSTALADO EM CAIXA DE PASSAGEM METÁLICA DE SOBREPOR DIM.: 200 X 200 X 100 MM, PRÓXIMO AO EQUIPAMENTO COMANDADO, H=1,50 M DO PISO ACABADO.'
        self.assertIsNone(names.equipamento(monitor, catalogo))
        self.assertEqual(names.da_legenda(monitor, catalogo), 'SDAI-010')
        # Emergência continua descartando: pode ser iluminação ou bomba; essa fica para a aprovação.
        self.assertIsNone(names.da_legenda('- SIRENE DE EMERGÊNCIA PNE INSTALADA NA PAREDE', catalogo))

    def test_equipment_names_follow_the_catalog_style(self):
        for nome, certo in (('ACIONADOR DE EMERGÊNCIA PNE', 'Acionador de emergência PNE'), ('DETECTOR MULTICRITÉRIO', 'Detector multicritério'),
                            ('FONTE AUXILIAR 24 VDC', 'Fonte auxiliar 24 VDC'), ('CONDULETE MÚLTIPLO X DE ALUMÍNIO', 'Condulete múltiplo X de alumínio'),
                            ('CÂMERA BULLET IP66', 'Câmera bullet IP66'), ('PAINEL VESDA', 'Painel VESDA'),
                            ('Sirene PNE', 'Sirene PNE'), ('sirene audiovisual', 'Sirene audiovisual'), ('  DETECTOR   LINEAR ', 'Detector linear')):
            with self.subTest(nome):
                self.assertEqual(names.padrao(nome), certo)
        # Cadastrar equipamento também segue o padrão, e o que já estava em maiúsculas é corrigido ao abrir.
        r = self.post('/catalog', dict(name='BOTOEIRA DE BOMBA', discipline='SDAI'))
        self.assertEqual(r.status_code, 201, r.json)
        self.assertEqual(next(c['name'] for c in self.get('/catalog').json if c['id'] == r.json['id']), 'Botoeira de bomba')
        with closing(sqlite3.connect(self.pasta/'quantitativos.sqlite3')) as db, db:
            db.execute("UPDATE catalog SET name='ACIONADOR DE EMERGÊNCIA PNE' WHERE id=?", (r.json['id'],))
        self.abrir()
        self.assertEqual(next(c['name'] for c in self.get('/catalog').json if c['id'] == r.json['id']), 'Acionador de emergência PNE')

    def test_new_equipment_from_the_legend_is_searched(self):
        # A linha não é de nada do catálogo: o usuário cadastra o equipamento ali mesmo, com o nome do dispositivo.
        caminho = f'/projects/{self.projeto}/legend-links'
        self.assertEqual(self.post(caminho, dict(itens=[dict(texto=ESTRANHO, novo=' - ')])).status_code, 400)
        r = self.post(caminho, dict(itens=[dict(texto=ESTRANHO, novo=ESTRANHO+' INSTALADO NA LAJE EM CAIXA OCTOGONAL')]))
        self.assertEqual(r.status_code, 200, r.json)
        [novo] = r.json['criados']
        # O nome segue o padrão do catálogo: só a primeira letra maiúscula, códigos como estão.
        self.assertEqual((novo['nome'], r.json['mudou']), ('Sensor pontual tipo S1', 1))
        catalogo = {c['id']: c for c in self.get('/catalog').json}
        self.assertEqual((catalogo[novo['id']]['name'], catalogo[novo['id']]['discipline']), ('Sensor pontual tipo S1', 'SDAI'))
        self.assertRegex(catalogo[novo['id']]['color'], r'^#[0-9a-f]{6}$')
        self.assertEqual([(l['texto'], l['equipamento'], l['nome']) for l in r.json['linhas']], [(ESTRANHO, novo['id'], 'Sensor pontual tipo S1')])
        # O mesmo nome de novo não duplica o catálogo.
        outra = self.post(caminho, dict(itens=[dict(texto=ESTRANHO+' B', novo=ESTRANHO.lower())])).json
        self.assertEqual(outra['criados'][0]['id'], novo['id'])
        self.assertEqual(len(self.get('/catalog').json), len(catalogo))
        # O símbolo da linha passa a ser procurado na planta, mesmo sem IA.
        self.patch(f'/projects/{self.projeto}/settings', dict(leitor='regras'))
        self.levantar()
        self.assertEqual(self.por_equipamento(self.arquivo, 'confirmed').get(novo['id']), 4)
        acoes = [e['action'] for e in self.get(f'/projects/{self.projeto}/audit').json]
        self.assertEqual(acoes.count('catalog.create'), 1)

    def test_decisions_are_checked(self):
        caminho = f'/projects/{self.projeto}/legend-links'
        for corpo in ({}, dict(itens=[]), dict(itens=[dict(texto='', equipamento=None)]), dict(itens=[dict(texto='X', equipamento='XPTO')]),
                      dict(itens=[dict(texto='X', equipamento=None, sugestao=dict(equipamento='SDAI-001', confianca=7))])):
            with self.subTest(corpo):
                self.assertEqual(self.post(caminho, corpo).status_code, 400)
        self.assertEqual(self.get(caminho).json, [])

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
        self.assertEqual(self.post('/projects', dict(name='Outro')).json['settings']['leitor'], 'servidor')
        self.assertEqual(self.patch(f'/projects/{self.projeto}/settings', dict(leitor='claude')).status_code, 400)
        opcoes = self.get(f'/projects/{self.projeto}/surveys').json['etapas']['leitor']
        self.assertEqual([o['chave'] for o in opcoes], ['regras', 'servidor', 'simulada'])
        self.assertEqual(stages.LEITORES['servidor'].versao, legenda_ia.VERSAO)


if __name__ == '__main__':
    unittest.main()
