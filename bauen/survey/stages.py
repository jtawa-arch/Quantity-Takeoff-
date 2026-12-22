"""Adaptadores das três etapas: quem executa cada uma e a volta para as regras.

Trocar uma etapa por um agente de IA é incluir uma linha em ADAPTADORES. O agente recebe as mesmas
entradas das regras, mais os limites de tempo e de custo. Se ele falhar, passar do limite ou
responder fora do contrato, a etapa é refeita por regras e a execução segue.
"""
from collections import namedtuple
from functools import partial
import logging
import time

from ..tasks import Cancelled
from . import agent, confirmer, contracts, counter, ia_simulada, legenda_ia, servidor_ia, validator

# ``situacao()`` diz, sem ir à rede, se o agente está pronto neste computador e o que falta.
Adaptador = namedtuple('Adaptador', 'rotulo funcao versao agente situacao', defaults=(False, None))
# Nome na tela e no Histórico. As chaves estão nos dados salvos e na API: não mudam com o nome.
ETAPAS = {'contador': 'Contador', 'validador': 'Inspetor', 'confirmador': 'Aprovador'}
REGRAS, SERVIDOR, SIMULADA = 'regras', 'servidor', 'simulada'
# Pago: continua no código e nos testes, mas não aparece para escolher. Ninguém deve gerar custo pela tela.
OCULTOS = {'claude'}
ADAPTADORES = {
    'contador': {REGRAS: Adaptador('Regras', counter.contar, counter.VERSAO)},
    'validador': {REGRAS: Adaptador('Regras', validator.validar, validator.VERSAO),
                  'servidor': Adaptador('Agente de IA (servidor)', servidor_ia.validar, servidor_ia.VERSAO, True, servidor_ia.situacao),
                  SIMULADA: Adaptador('IA simulada (teste)', partial(servidor_ia.validar, simulada=True), ia_simulada.VERSAO_VALIDADOR, True, ia_simulada.situacao),
                  'claude': Adaptador('Agente de IA (Claude)', agent.validar, agent.VERSAO, True, agent.situacao)},
    'confirmador': {REGRAS: Adaptador('Regras', confirmer.confirmar, confirmer.VERSAO)}}
# Leitor de legenda: as regras sempre leem; a IA só liga ao catálogo o que as regras não ligaram.
LEITORES = {REGRAS: Adaptador('Regras', None, 'regras'),
            'servidor': Adaptador('Agente de IA (servidor)', legenda_ia.ligar, legenda_ia.VERSAO, True, servidor_ia.situacao),
            SIMULADA: Adaptador('IA simulada (teste)', partial(legenda_ia.ligar, simulada=True), ia_simulada.VERSAO_LEGENDA, True, ia_simulada.situacao)}
_saidas = {'contador': 'candidato', 'validador': 'parecer', 'confirmador': 'decisao'}


def executar(etapa, escolha, *entradas, esperados=None, limites=None):
    """Roda uma etapa com a implementação escolhida. Devolve (registros conferidos, nota da execução)."""
    inicio, nota = time.perf_counter(), {'etapa': etapa, 'pedida': escolha, 'implementacao': escolha, 'aviso': None}
    adaptador, saida = ADAPTADORES[etapa].get(escolha) or ADAPTADORES[etapa][REGRAS], None
    if adaptador.agente:
        try:
            saida = contracts.conferir(_saidas[etapa], adaptador.funcao(*entradas, limites), esperados)
            if getattr(saida, 'relatorio', None):   # Agente × regras, sobre os mesmos candidatos.
                nota['comparacao'] = saida.relatorio
        except Cancelled:
            raise
        except Exception as erro:
            if not isinstance(erro, (contracts.LimiteAtingido, contracts.ForaDoContrato, agent.Indisponivel)):
                logging.getLogger(__name__).exception('Falha do agente na etapa %s', etapa)
            motivo = str(erro) if isinstance(erro, (contracts.LimiteAtingido, agent.Indisponivel)) else (
                'respondeu fora do formato combinado' if isinstance(erro, contracts.ForaDoContrato) else 'falhou')
            nota['aviso'] = f'{adaptador.rotulo} {motivo}. {ETAPAS[etapa]} feito por regras.'
            adaptador = ADAPTADORES[etapa][REGRAS]
        nota.update(chamadas=limites.chamadas, custo_usd=round(limites.gasto, 4))
    if saida is None:
        nota['implementacao'] = REGRAS
        saida = contracts.conferir(_saidas[etapa], adaptador.funcao(*entradas), esperados)
    nota.update(versao=adaptador.versao, segundos=round(time.perf_counter()-inicio, 2))
    return saida, nota


def opcoes():
    """Implementações de cada etapa, para a tela de configuração."""
    def item(chave, a):
        estado = a.situacao() if a.situacao else {'pronto': True, 'falta': None}
        return {'chave': chave, 'rotulo': a.rotulo, 'agente': a.agente, 'pronto': estado['pronto'], 'falta': estado['falta']}
    return {**{etapa: [item(chave, a) for chave, a in escolhas.items() if chave not in OCULTOS] for etapa, escolhas in ADAPTADORES.items()},
            'leitor': [item(chave, a) for chave, a in LEITORES.items()]}
