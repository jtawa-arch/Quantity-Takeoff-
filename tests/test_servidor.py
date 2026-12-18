"""Cliente do servidor BAUEN: ativação, token no cofre e chamadas, com a rede simulada."""
from datetime import datetime, timezone
import io
import json
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch
import uuid

from bauen import servidor
from bauen.app import create_app
from bauen.db import connect

H = {'X-Bauen-Client': '1'}
TOKEN = 'qto_'+'b'*43


class Rede:
    """Faz o papel de urlopen: guarda os pedidos e devolve as respostas da fila."""

    def __init__(self, *respostas):
        self.respostas, self.pedidos = list(respostas), []

    def __call__(self, pedido, timeout):
        self.pedidos.append((pedido, timeout))
        status, corpo = self.respostas.pop(0)
        if isinstance(corpo, Exception):
            raise corpo
        dados = json.dumps(corpo).encode()
        if status >= 400:
            raise urllib.error.HTTPError(pedido.full_url, status, 'erro', {}, io.BytesIO(dados))
        return io.BytesIO(dados)

    def corpo(self, n=-1):
        return json.loads(self.pedidos[n][0].data)


class ClienteTest(unittest.TestCase):
    def setUp(self):
        self.cofre = servidor.CofreMemoria()
        troca = patch.object(servidor, '_cofre', self.cofre)
        troca.start()
        self.addCleanup(troca.stop)

    def test_activation_keeps_the_token_only_in_the_vault(self):
        rede = Rede((200, dict(ok=True, token=TOKEN, computador_id='c1', nome='PC-01', rotulo='Obra A')))
        self.assertEqual(servidor.ativar('abcd-efgh-jkmn', 'PC-01', abrir=rede), dict(nome='PC-01', rotulo='Obra A'))
        pedido, _ = rede.pedidos[0]
        self.assertEqual(pedido.full_url, servidor.ENDERECO+'/functions/v1/ativar')
        self.assertIsNone(pedido.get_header('Authorization'))
        self.assertEqual(rede.corpo(), dict(codigo='abcd-efgh-jkmn', nome='PC-01', versao_app=servidor.__version__))
        self.assertEqual(self.cofre.ler()['token'], TOKEN)
        estado = servidor.estado(consultar=False)
        self.assertEqual((estado['ativado'], estado['nome']), (True, 'PC-01'))
        self.assertNotIn(TOKEN, json.dumps(estado))

    def test_a_bad_code_is_refused_and_nothing_is_kept(self):
        rede = Rede((403, dict(ok=False, erro='codigo_invalido', mensagem='Código de ativação inválido.')))
        with self.assertRaises(servidor.Recusa) as erro:
            servidor.ativar('XXXX', 'PC', abrir=rede)
        self.assertEqual((erro.exception.status, erro.exception.codigo, erro.exception.mensagem), (403, 'codigo_invalido', 'Código de ativação inválido.'))
        self.assertIsNone(self.cofre.ler())

    def test_calls_carry_the_token_and_errors_become_refusals(self):
        with self.assertRaises(servidor.Recusa) as erro:          # Sem ativação, nem tenta.
            servidor.ia(dict(etapa='validador'), 60, abrir=Rede())
        self.assertEqual(erro.exception.codigo, 'nao_ativado')
        self.cofre.gravar(dict(token=TOKEN, nome='PC'))
        rede = Rede((200, dict(ok=True, pareceres=[])), (403, dict(ok=False, erro='desativado', mensagem='Desativado.', situacao=dict(gasto_dia=0))),
                    (502, '<html>'), (0, urllib.error.URLError('sem rede')), (0, TimeoutError()))
        self.assertEqual(servidor.ia(dict(etapa='validador'), 90, abrir=rede), dict(ok=True, pareceres=[]))
        pedido, tempo = rede.pedidos[0]
        self.assertEqual((pedido.full_url, pedido.get_header('Authorization'), tempo), (servidor.ENDERECO+'/functions/v1/ia', 'Bearer '+TOKEN, 90))
        self.assertEqual(rede.corpo(), dict(etapa='validador', versao_app=servidor.__version__))
        for codigo, status in (('desativado', 403), ('indisponivel', 502), ('sem_conexao', 0), ('sem_conexao', 0)):
            with self.subTest(codigo), self.assertRaises(servidor.Recusa) as erro:
                servidor.ia(dict(etapa='validador'), 60, abrir=rede)
            self.assertEqual((erro.exception.codigo, erro.exception.status), (codigo, status))

    def test_status_shows_the_server_warning(self):
        self.cofre.gravar(dict(token=TOKEN, nome='PC'))
        estado = servidor.estado(abrir=Rede((403, dict(ok=False, erro='desativado', mensagem='Este computador foi desativado.', situacao=dict(gasto_dia=0)))))
        self.assertEqual((estado['codigo'], estado['aviso'], estado['situacao']), ('desativado', 'Este computador foi desativado.', dict(gasto_dia=0)))
        estado = servidor.estado(abrir=Rede((200, dict(ok=True, situacao=dict(gasto_dia=0.5)))))
        self.assertEqual((estado['aviso'], estado['situacao']), (None, dict(gasto_dia=0.5)))
        servidor.esquecer()
        self.assertFalse(servidor.estado()['ativado'])

    def test_server_address_can_be_changed_for_tests(self):
        with patch.dict('os.environ', QTO_SERVIDOR='http://127.0.0.1:9/'):
            self.assertEqual(servidor.endereco(), 'http://127.0.0.1:9')


class TelaTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.temp.cleanup)
        self.app = create_app(Path(self.temp.name)/'data')
        self.cliente = self.app.test_client()
        self.cofre = servidor.CofreMemoria()
        troca = patch.object(servidor, '_cofre', self.cofre)
        troca.start()
        self.addCleanup(troca.stop)

    def test_activate_see_usage_and_forget(self):
        self.assertFalse(self.cliente.get('/api/v1/ia').json['ativado'])
        self.assertEqual(self.cliente.post('/api/v1/ia/ativar', json=dict(codigo='', nome='PC'), headers=H).status_code, 400)
        recusa = servidor.Recusa(403, 'codigo_invalido', 'Código de ativação inválido.')
        with patch.object(servidor, '_post', side_effect=recusa):
            r = self.cliente.post('/api/v1/ia/ativar', json=dict(codigo='ABCD-EFGH-JKMN', nome='PC'), headers=H)
        self.assertEqual((r.status_code, r.json['error']), (403, 'Código de ativação inválido.'))
        respostas = [dict(ok=True, token=TOKEN, nome='PC 01', computador_id='c1'), dict(ok=True, situacao=dict(gasto_dia=0, limite_dia=2))]
        with patch.object(servidor, '_post', side_effect=lambda *a, **k: respostas.pop(0)):
            r = self.cliente.post('/api/v1/ia/ativar', json=dict(codigo='ABCD-EFGH-JKMN', nome='  PC   01 '), headers=H)
        self.assertEqual(r.status_code, 200)
        self.assertEqual((r.json['ativado'], r.json['nome'], r.json['situacao'], r.json['uso']), (True, 'PC 01', dict(gasto_dia=0, limite_dia=2), dict(levantamentos=0, chamadas=0)))
        self.assertNotIn(TOKEN, r.get_data(as_text=True))
        self.assertEqual(self.cliente.delete('/api/v1/ia/ativacao').status_code, 403)   # Só pela tela do programa.
        r = self.cliente.delete('/api/v1/ia/ativacao', headers=H)
        self.assertEqual((r.status_code, r.json['ativado'], self.cofre.ler()), (200, False, None))

    def test_monthly_usage_counts_only_server_ai(self):
        agora = datetime(2026, 12, 18, 12, tzinfo=timezone.utc)
        db = self.app.config['DB_PATH']
        with connect(db) as c:
            linhas = (('a', '2026-12-10T10:00:00+00:00', dict(validador=dict(pedida='servidor', chamadas=3))),
                      ('b', '2026-12-11T10:00:00+00:00', dict(validador=dict(pedida='claude', chamadas=5))),
                      ('c', '2026-11-30T10:00:00+00:00', dict(validador=dict(pedida='servidor', chamadas=7))),
                      ('d', '2026-12-12T10:00:00+00:00', dict(validador=dict(pedida='servidor', chamadas=0))))
            c.execute('PRAGMA foreign_keys=OFF')
            for id, criado, etapas in linhas:
                c.execute("INSERT INTO survey_runs(id,project_id,status,scope_json,options_json,summary_json,created) VALUES(?,?,?,?,?,?,?)",
                          (id, 'p', 'completed', '{}', '{}', json.dumps(dict(etapas=etapas)), criado))
        self.assertEqual(servidor.uso_do_mes(db, agora), dict(levantamentos=2, chamadas=3))


@unittest.skipUnless(sys.platform == 'win32', 'Gerenciador de Credenciais só existe no Windows')
class CofreWindowsTest(unittest.TestCase):
    def test_write_read_and_delete(self):
        cofre = servidor.CofreWindows('BAUEN Quantitativos/teste-'+uuid.uuid4().hex[:8])
        self.addCleanup(cofre.apagar)
        self.assertIsNone(cofre.ler())
        cofre.gravar(dict(token=TOKEN, nome='PC de teste ç', id='c1'))
        self.assertEqual(cofre.ler(), dict(token=TOKEN, nome='PC de teste ç', id='c1'))
        cofre.apagar()
        self.assertIsNone(cofre.ler())
        cofre.apagar()                                             # Apagar de novo não é erro.


if __name__ == '__main__':
    unittest.main()
