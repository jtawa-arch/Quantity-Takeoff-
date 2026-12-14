"""Do texto da legenda (ou do nome do bloco) para o equipamento do catálogo.

Os projetos escrevem o mesmo equipamento de muitas formas: detector óptico, sensor de fumaça,
detetor de fumo. As palavras viram conceitos e o equipamento é reconhecido quando todos os
conceitos do nome dele aparecem, a começar pelo que ele é (detector, acionador, central…).
"""
from difflib import get_close_matches
import re

from ..floors import plain

# Palavra → conceito. O conceito vazio é uma palavra que não ajuda a distinguir nada.
CONCEITOS = {
    'DETECTOR': 'DETECTOR DETETOR SENSOR DET',
    'FUMACA': 'FUMACA FUMO OPTICO OTICO FOTOELETRICO OPTOELETRONICO IONICO FUM',
    'TEMPERATURA': 'TEMPERATURA TERMICO TERMOVELOCIMETRICO TERMOVELOCIMETRO CALOR TEMP TERM',
    'ACIONADOR': 'ACIONADOR ACION',
    'BOTOEIRA': 'BOTOEIRA BOTAO',
    'AVISADOR': 'AVISADOR SIRENE SIRENA BUZINA AUDIOVISUAL SONOROVISUAL ESTROBO ESTROBOSCOPICO SOUNDER AVIS',
    'SINALIZADOR': 'SINALIZADOR INDICADOR',
    'SONORO': 'SONORO SONORA VISUAL ACUSTICO ACUSTICA',
    'CENTRAL': 'CENTRAL', 'PAINEL': 'PAINEL QUADRO',
    'ALARME': 'ALARME INCENDIO DETECCAO SDAI ENDERECAVEL FACP',
    'MODULO': 'MODULO INTERFACE', 'RELE': 'RELE', 'MONITOR': 'MONITOR MONITORAMENTO ENTRADA SUPERVISAO', 'COMANDO': 'COMANDO CONTROLE ACIONAMENTO SAIDA',
    'FONTE': 'FONTE', 'VESDA': 'VESDA ASPIRACAO PRECOCE LASER', 'DUTO': 'DUTO DUTOS',
    'BATERIA': 'BATERIA', 'REPETIDOR': 'REPETIDOR REPETIDORA ANUNCIADOR', 'ISOLADOR': 'ISOLADOR', 'LINEAR': 'LINEAR FEIXE BEAM PROJETADO',
    'CHAMA': 'CHAMA', 'GAS': 'GAS GLP MONOXIDO CO', 'PRESENCA': 'PRESENCA MOVIMENTO INFRAVERMELHO ABERTURA', 'VIDRO': 'VIDRO',
    'HIDRANTE': 'HIDRANTE BOMBA', 'EMERGENCIA': 'EMERGENCIA ILUMINACAO LUMINARIA',
    '': 'MANUAL PONTUAL PONTO TIPO SISTEMA CONVENCIONAL ANALOGICO NOVO EXISTENTE EQUIPAMENTO DISPOSITIVO SIMBOLO INTELIGENTE '
        'DE DA DO DAS DOS E A O AS OS EM NA NO NAS NOS COM PARA POR OU AO SEM UM UMA C P'}
PALAVRAS = {palavra: conceito for conceito, palavras in CONCEITOS.items() for palavra in palavras.split()}
_LONGAS = [p for p in PALAVRAS if len(p) >= 6]
# Cada equipamento do catálogo inicial: o que ele é, o que precisa aparecer junto e o que o descarta.
OUTRO = {'BATERIA', 'REPETIDOR', 'HIDRANTE', 'GAS', 'EMERGENCIA'}
PERFIS = {
    'SDAI-001': [('DETECTOR', {'FUMACA'}, {'LINEAR', 'VESDA', 'DUTO', 'CHAMA', 'GAS', 'PRESENCA'})],
    'SDAI-002': [('DETECTOR', {'TEMPERATURA'}, {'LINEAR', 'DUTO', 'CHAMA', 'GAS', 'PRESENCA'})],
    'SDAI-003': [('ACIONADOR', set(), OUTRO), ('BOTOEIRA', {'ALARME'}, OUTRO), ('BOTOEIRA', {'VIDRO'}, OUTRO)],
    'SDAI-004': [('AVISADOR', set(), OUTRO), ('SINALIZADOR', {'SONORO'}, OUTRO), ('SINALIZADOR', {'AVISADOR'}, OUTRO)],
    'SDAI-005': [('CENTRAL', {'ALARME'}, OUTRO | {'VESDA'}), ('PAINEL', {'ALARME'}, OUTRO | {'VESDA', 'COMANDO'})],
    'SDAI-006': [('FONTE', set(), {'HIDRANTE', 'EMERGENCIA'})],
    'SDAI-007': [('PAINEL', {'VESDA'}, set()), ('CENTRAL', {'VESDA'}, set()), ('DETECTOR', {'VESDA'}, set()), ('VESDA', set(), set())],
    'SDAI-008': [('MODULO', {'COMANDO'}, {'RELE', 'MONITOR', 'ISOLADOR'})],
    'SDAI-009': [('MODULO', {'RELE'}, {'ISOLADOR'})],
    'SDAI-010': [('MODULO', {'MONITOR'}, {'RELE', 'COMANDO', 'ISOLADOR'})],
    'SDAI-011': [('DETECTOR', {'DUTO'}, {'VESDA'})]}


def _singular(palavra):
    for fim, troca in (('OES', 'AO'), ('AES', 'AO'), ('RES', 'R'), ('AIS', 'AL'), ('EIS', 'EL'), ('NS', 'M'), ('S', '')):
        if len(palavra) > 4 and palavra.endswith(fim):
            return palavra[:-len(fim)]+troca
    return palavra


def conceitos(texto):
    """Conceitos do texto, na ordem em que aparecem; palavra desconhecida fica como está."""
    saida = []
    for palavra in re.findall(r'[A-Z0-9]+', plain(texto)):
        forma = palavra if palavra in PALAVRAS else _singular(palavra)
        if forma not in PALAVRAS and len(forma) >= 6:      # Grafia trocada por uma letra: ACINADOR, DECTETOR.
            forma = next(iter(get_close_matches(forma, _LONGAS, 1, .86)), forma)
        conceito = PALAVRAS.get(forma, forma)
        if conceito:
            saida.append(conceito)
    return saida


def _comeca(partes, nucleo):
    """O que o texto descreve é o próprio equipamento: antes dele só cabem códigos (DF, 01, 24V)."""
    for parte in partes:
        if parte == nucleo:
            return True
        if len(parte) > 3 and not any(c.isdigit() for c in parte):
            return False
    return False


def equipamento(texto, catalogo):
    """Equipamento descrito pelo texto, ou None. ``catalogo``: linhas com id e name.

    Quando mais de um serve, vale o nome mais completo; em empate, o primeiro do catálogo.
    """
    partes = conceitos(texto)
    todos, melhor = set(partes), None
    for linha in catalogo:
        perfis = PERFIS.get(linha['id'])
        if perfis is None:                                 # Cadastrado pelo usuário: o nome inteiro precisa aparecer.
            nome = conceitos(linha['name'])
            if not nome:
                continue
            perfis = [(nome[0], set(nome[1:]), set())]
        for nucleo, exige, recusa in perfis:
            if _comeca(partes, nucleo) and exige <= todos and not recusa & todos:
                peso = (linha['id'] not in PERFIS, len(exige))
                if melhor is None or peso > melhor[0]:
                    melhor = (peso, linha['id'])
    return melhor and melhor[1]


def parece_sdai(texto):
    """Descreve um aparelho de detecção e alarme, mesmo sem equipamento correspondente no catálogo."""
    partes = conceitos(texto)
    todos = set(partes)
    if todos & {'HIDRANTE', 'EMERGENCIA', 'PRESENCA'}:
        return False
    return (any(_comeca(partes, nucleo) for nucleo in ('DETECTOR', 'ACIONADOR', 'AVISADOR', 'VESDA', 'ISOLADOR', 'MODULO'))
            or 'ALARME' in todos and any(_comeca(partes, nucleo) for nucleo in ('CENTRAL', 'PAINEL', 'BOTOEIRA', 'SINALIZADOR')))
