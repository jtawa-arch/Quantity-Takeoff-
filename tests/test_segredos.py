"""O verificador de segredos reprova chaves no repositório e qualquer menção no instalador."""
import base64
import importlib.util
import io
import json
import tempfile
import unittest
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

_caminho = Path(__file__).resolve().parent.parent/'scripts'/'verificar_segredos.py'
_spec = importlib.util.spec_from_file_location('verificar_segredos', _caminho)
segredos = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(segredos)

# Montadas aqui, para o próprio teste não conter uma chave que reprove o repositório.
CHAVE_ANTHROPIC = 'sk-'+'ant-'+'api03-'+'A'*40
CHAVE_SUPABASE = 'sb_'+'secret_'+'B'*32
CHAVE_GOOGLE = 'AI'+'za'+'C'*35
CHAVE_GOOGLE_NOVA = 'AQ'+'.'+'Ab'+'D'*48
PAPEL = 'service'+'_role'


def _jwt(papel):
    parte = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b'=').decode()
    return f"{parte({'alg': 'HS256', 'typ': 'JWT'})}.{parte({'iss': 'supabase', 'role': papel})}.{'c'*43}"


class ProcurarTests(unittest.TestCase):
    def test_reprova_chaves_em_qualquer_modo(self):
        for valor in (CHAVE_ANTHROPIC, CHAVE_SUPABASE, CHAVE_GOOGLE, CHAVE_GOOGLE_NOVA, _jwt(PAPEL)):
            with self.subTest(valor=valor[:12]):
                achados = segredos.procurar(f'linha 1\nKEY = "{valor}"\n'.encode())
                self.assertEqual(len(achados), 1)
                self.assertEqual(achados[0][0], 2)
                self.assertNotIn(valor, achados[0][2])      # O valor aparece mascarado.

    def test_jwt_anonimo_e_palavra_solta_passam_no_repositorio(self):
        texto = f'anon = "{_jwt("anon")}"\n# a {PAPEL} fica só no servidor\n'.encode()
        self.assertEqual(segredos.procurar(texto), [])

    def test_instalador_reprova_ate_a_palavra(self):
        texto = f'# a {PAPEL} fica só no servidor\nprefixo = "sk-"+"ant-"\nok = "sk-' 'ant-"\n'.encode()
        descricoes = [d for _, d, _ in segredos.procurar(texto, estrito=True)]
        self.assertEqual(descricoes, ['menção a service_role', 'prefixo de chave da Anthropic'])


class BundleTests(unittest.TestCase):
    def _rodar(self, pasta):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()) as erro:
            codigo = segredos.main(['--bundle', str(pasta)])
        return codigo, erro.getvalue()

    def test_pasta_limpa_passa(self):
        with tempfile.TemporaryDirectory() as pasta:
            Path(pasta, 'app.js').write_text('fetch(SUPABASE_URL+"/functions/v1/ia")', encoding='utf-8')
            self.assertEqual(self._rodar(pasta), (0, ''))

    def test_chave_dentro_de_zip_dentro_de_zip_reprova(self):
        with tempfile.TemporaryDirectory() as pasta:
            interno = io.BytesIO()
            with zipfile.ZipFile(interno, 'w') as z:
                z.writestr('config.json', json.dumps({'key': CHAVE_ANTHROPIC}))
            with zipfile.ZipFile(Path(pasta, 'recursos.zip'), 'w') as z:
                z.writestr('dados/interno.zip', interno.getvalue())
            codigo, erro = self._rodar(pasta)
            self.assertEqual(codigo, 1)
            self.assertIn('recursos.zip!dados/interno.zip!config.json:1: chave da Anthropic', erro)
            self.assertNotIn(CHAVE_ANTHROPIC, erro)

    def test_binario_com_a_palavra_reprova(self):
        with tempfile.TemporaryDirectory() as pasta:
            Path(pasta, 'motor.dll').write_bytes(b'\x00\x01'+PAPEL.encode()+b'\xff')
            self.assertEqual(self._rodar(pasta)[0], 1)


class RepositorioTests(unittest.TestCase):
    def test_repositorio_atual_esta_limpo(self):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()) as erro:
            self.assertEqual(segredos.main([]), 0, erro.getvalue())


if __name__ == '__main__':
    unittest.main()
