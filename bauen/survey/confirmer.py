"""Etapa 3, por regras: aplica a política de confirmação do projeto.

Só confirma o que é válido e alcança o limiar. O suspeito e o que fica abaixo vão para a fila de
revisão; o rejeitado nunca é confirmado e continua visível para auditoria.
"""
from . import contracts

NOME, VERSAO = contracts.REGRA, 'confirmador-regras-1'


def confirmar(pareceres, politica):
    """Uma decisão por parecer. ``politica['limiar']`` é a confiança mínima, de 0 a 1."""
    limiar, saida = politica['limiar'], []
    for parecer in pareceres:
        if parecer['resultado'] == 'rejeitado':
            acao, motivo = 'rejeitar', parecer['motivo']
        elif parecer['resultado'] == 'valido' and parecer['confianca'] >= limiar:
            acao, motivo = 'confirmar', f"{parecer['motivo']} Válido e acima do limiar de {limiar:.0%}."
        elif parecer['resultado'] == 'valido':
            # Arredonda para baixo, como a tela: 89,9% não pode aparecer como 90%.
            acao, motivo = 'revisar', f"{parecer['motivo']} Confiança de {int(parecer['confianca']*100+1e-6)}%, abaixo do limiar de {limiar:.0%}."
        else:
            acao, motivo = 'revisar', parecer['motivo']
        saida.append(contracts.registro('decisao', candidato=parecer['candidato'], acao=acao, motivo=motivo[:500], confianca=parecer['confianca'],
                                        origem=NOME, versao_do_agente=VERSAO))
    return saida
