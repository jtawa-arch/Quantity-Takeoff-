"""Procura chaves que não podem ir para o repositório nem para o instalador.

    python scripts/verificar_segredos.py               # repositório: arquivos versionados e novos
    python scripts/verificar_segredos.py --bundle DIR  # o que vai no instalador; abre ZIPs por dentro

No repositório, só valores de chave reprovam: ``sk-ant-…``, ``sb_secret_…`` e tokens JWT com papel
``service_role``. A palavra solta pode aparecer em documentação e no código do servidor.

No instalador, a regra é mais dura: nem a palavra ``service_role``, nem o prefixo ``sk-ant-``, nem
``sb_secret_`` podem aparecer em nenhum arquivo. O app não precisa deles para nada.

Sai com código 1 se encontrar algo, para o build parar. Os valores aparecem mascarados.
"""
import argparse
import base64
import binascii
import io
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
LIMITE = 200*1024*1024          # Arquivos maiores não são lidos: avisa e reprova, para não passar sem olhar.

CHAVES = [(re.compile(rb'sk-ant-[A-Za-z0-9_\-]{16,}'), 'chave da Anthropic'),
          (re.compile(rb'sb_secret_[A-Za-z0-9_\-]{16,}'), 'chave secreta do Supabase'),
          (re.compile(rb'AIza[0-9A-Za-z_\-]{35}'), 'chave de API do Google (Gemini)'),
          (re.compile(rb'(?<![A-Za-z0-9])AQ\.[A-Za-z0-9_\-]{40,}'), 'chave de API do Google (formato AQ.)')]
JWT = re.compile(rb'eyJ[A-Za-z0-9_\-]{8,}\.(eyJ[A-Za-z0-9_\-]{8,})\.[A-Za-z0-9_\-]{8,}')
# No instalador, qualquer menção reprova.
PALAVRAS = [(re.compile(rb'sk-ant-'), 'prefixo de chave da Anthropic'),
            (re.compile(rb'service_role'), 'menção a service_role'),
            (re.compile(rb'sb_secret_'), 'prefixo de chave secreta do Supabase')]


def _papel(payload):
    """Papel declarado no corpo de um JWT, ou None se não for um JWT legível."""
    try:
        corpo = base64.urlsafe_b64decode(payload+b'='*(-len(payload) % 4))
        return json.loads(corpo).get('role')
    except (binascii.Error, ValueError, AttributeError):
        return None


def _mascara(valor):
    texto = valor.decode('ascii', 'replace')
    return texto[:10]+'…' if len(texto) > 10 else texto


def procurar(conteudo, estrito=False):
    """Achados em um conteúdo: lista de (linha, descrição, trecho mascarado)."""
    achados = []
    regras = CHAVES+(PALAVRAS if estrito else [])
    for numero, linha in enumerate(conteudo.split(b'\n'), 1):
        for padrao, descricao in regras:
            achados += [(numero, descricao, _mascara(m.group(0))) for m in padrao.finditer(linha)]
        for m in JWT.finditer(linha):
            if _papel(m.group(1)) == 'service_role':
                achados.append((numero, 'token JWT com papel service_role', _mascara(m.group(0))))
    return achados


def _conteudos(caminho, nome):
    """O arquivo e, se for ZIP, cada arquivo dentro dele, inclusive ZIPs dentro de ZIPs."""
    dados = caminho.read_bytes() if isinstance(caminho, Path) else caminho
    yield nome, dados
    if dados[:4] == b'PK\x03\x04':
        try:
            with zipfile.ZipFile(io.BytesIO(dados)) as pacote:
                for item in pacote.infolist():
                    if not item.is_dir():
                        yield from _conteudos(pacote.read(item), f'{nome}!{item.filename}')
        except zipfile.BadZipFile:
            pass


def _arquivos_do_repositorio():
    saida = subprocess.run(['git', 'ls-files', '-z', '--cached', '--others', '--exclude-standard'],
                           cwd=RAIZ, capture_output=True, check=True).stdout
    return [RAIZ/nome for nome in saida.decode('utf-8').split('\0') if nome]


def verificar(arquivos, estrito, base):
    problemas = []
    for arquivo in arquivos:
        if not arquivo.is_file():
            continue
        nome = arquivo.relative_to(base).as_posix()
        if arquivo.stat().st_size > LIMITE:
            problemas.append(f'{nome}: arquivo grande demais para conferir ({arquivo.stat().st_size} bytes)')
            continue
        for rotulo, dados in _conteudos(arquivo, nome):
            problemas += [f'{rotulo}:{linha}: {descricao} ({trecho})' for linha, descricao, trecho in procurar(dados, estrito)]
    return problemas


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--bundle', type=Path, help='pasta com o que vai no instalador (regra estrita)')
    args = parser.parse_args(argv)
    if args.bundle:
        base = args.bundle.resolve()
        if not base.is_dir():
            parser.error(f'Pasta não encontrada: {base}')
        problemas = verificar(sorted(base.rglob('*')), True, base)
    else:
        problemas = verificar(_arquivos_do_repositorio(), False, RAIZ)
    if problemas:
        print('SEGREDOS ENCONTRADOS. Remova antes de continuar e, se for uma chave real, revogue-a:', file=sys.stderr)
        print('\n'.join('  '+p for p in problemas), file=sys.stderr)
        return 1
    print('Nenhum segredo encontrado.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
