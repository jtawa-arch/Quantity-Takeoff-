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
    # Módulo de comando: o de sirenes e o relé têm a mesma função e são um equipamento só.
    'SDAI-008': [('MODULO', {'COMANDO'}, {'MONITOR', 'ISOLADOR'}), ('MODULO', {'RELE'}, {'MONITOR', 'ISOLADOR'})],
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


# Palavras que começam a descrição da instalação: o nome do dispositivo é o que vem antes.
INSTALACAO = {'INSTALADO', 'INSTALADA', 'INSTALADOS', 'INSTALADAS', 'INSTALACAO', 'FIXADO', 'FIXADA', 'FIXACAO',
              'EMBUTIDO', 'EMBUTIDA', 'SOBREPOR', 'APARENTE', 'MONTADO', 'MONTADA', 'LOCALIZADO', 'LOCALIZADA',
              'POSICIONADO', 'POSICIONADA', 'PROXIMO', 'PROXIMA', 'JUNTO', 'ACIMA', 'ABAIXO', 'ALTURA', 'DIM',
              'EM', 'NA', 'NO', 'NAS', 'NOS', 'COM', 'H', 'ATE', 'TETO', 'LAJE', 'FORRO', 'PAREDE', 'PISO'}
LIGACOES = {'DE', 'DA', 'DO', 'DAS', 'DOS', 'E', 'PARA', 'A', 'TIPO'}
MAX_NOME = 80


def dispositivo(texto):
    """O nome do dispositivo de uma linha da legenda, sem a descrição da instalação.

    "- DETECTOR MULTICRITÉRIO INSTALADO NA LAJE EM CAIXA OCTOGONAL..." vira "DETECTOR MULTICRITÉRIO"."""
    texto = ' '.join(str(texto).split()).lstrip('-–—•·*. ')
    for corte in (',', ';', ':', '(', '=', ' - ', ' – '):
        texto = texto.split(corte)[0]
    palavras = texto.split()
    for n, palavra in enumerate(palavras):
        limpa = plain(palavra)
        seguinte = palavras[n+1] if n+1 < len(palavras) else ''
        if n and (limpa in INSTALACAO or (limpa == 'A' and (seguinte[:1].isdigit() or plain(seguinte) == 'H'))):
            palavras = palavras[:n]
            break
    while len(palavras) > 1 and plain(palavras[-1]) in LIGACOES:
        palavras.pop()
    return ' '.join(palavras)[:MAX_NOME].strip()


# Siglas que continuam em maiúsculas no nome do equipamento, como no catálogo (Fonte auxiliar 24 VDC).
SIGLAS = {'PNE', 'PCD', 'SDAI', 'VESDA', 'VDC', 'VCA', 'VAC', 'AC', 'DC', 'CDI', 'LED', 'IP', 'CFTV', 'RCE', 'SCA', 'BMS',
          'UPS', 'RF', 'GLP', 'CO', 'CO2', 'NBR', 'ABNT', 'PCI', 'POE', 'NVR', 'DVR', 'PTZ', 'CA', 'CC', 'USB', 'TV', 'QDC',
          'QGBT', 'RJ', 'UTP', 'HDMI', 'IR', 'GPS', 'NA', 'NF', 'AM', 'AV', 'DF', 'MM', 'MC', 'MR', 'TM', 'SPK', 'ID'}
MINUSCULAS = {'DE', 'DA', 'DO', 'DAS', 'DOS', 'E', 'EM', 'NA', 'NO', 'NAS', 'NOS', 'A', 'O', 'AS', 'OS', 'AO', 'AOS',
              'COM', 'SEM', 'POR', 'PARA', 'OU', 'UM', 'UMA'}


def _palavras(nome):
    """Palavras que dizem o que é o equipamento: sem acento, sem conectivos e sem pontuação."""
    return {p for p in re.findall(r'[A-Z0-9]+', plain(nome)) if p not in MINUSCULAS}


def parecido(nome, outros):
    """O primeiro dos ``outros`` com as mesmas palavras de ``nome``, uma lista dentro da outra, ou None."""
    meu = _palavras(nome)
    for outro in outros:
        dele = _palavras(outro)
        if meu and dele and (meu <= dele or dele <= meu):
            return outro
    return None


def padrao(nome):
    """Nome de equipamento no padrão do catálogo: só a primeira letra maiúscula, siglas e códigos como estão.

    "ACIONADOR DE EMERGÊNCIA PNE" vira "Acionador de emergência PNE". Nome já escrito com
    maiúsculas e minúsculas fica como a pessoa escreveu, só com a primeira letra maiúscula."""
    nome = ' '.join(str(nome).split())
    if nome.upper() == nome:
        palavras = []
        for n, palavra in enumerate(nome.split()):
            limpa = re.sub(r'[^A-Z0-9]', '', plain(palavra))
            sigla = (any(c.isdigit() for c in palavra) or (limpa in SIGLAS and not (n and limpa in MINUSCULAS))
                     or (len(limpa) == 1 and n and limpa not in MINUSCULAS))
            palavras.append(palavra if sigla else palavra.lower())
        nome = ' '.join(palavras)
    return nome[:1].upper()+nome[1:]


def da_legenda(texto, catalogo):
    """Equipamento de uma linha da legenda: pelo texto inteiro e, se não der, só pelo nome do dispositivo.

    A descrição da instalação ("EM CAIXA DE PASSAGEM", "NA PAREDE") às vezes atrapalha o nome."""
    return equipamento(texto, catalogo) or equipamento(dispositivo(texto), catalogo)


def parece_sdai(texto):
    """Descreve um aparelho de detecção e alarme, mesmo sem equipamento correspondente no catálogo."""
    partes = conceitos(texto)
    todos = set(partes)
    if todos & {'HIDRANTE', 'EMERGENCIA', 'PRESENCA'}:
        return False
    return (any(_comeca(partes, nucleo) for nucleo in ('DETECTOR', 'ACIONADOR', 'AVISADOR', 'VESDA', 'ISOLADOR', 'MODULO'))
            or 'ALARME' in todos and any(_comeca(partes, nucleo) for nucleo in ('CENTRAL', 'PAINEL', 'BOTOEIRA', 'SINALIZADOR')))
