"""Dados locais: pareceres guardados, backup ao abrir e projeto compartilhado em arquivo .qto."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
import zipfile

from bauen import project_package, storage
from bauen.app import create_app
from test_survey import Caso, TERREO

H = {'X-Bauen-Client': '1'}


def _linhas(pasta, sql, *args):
    with closing(sqlite3.connect(Path(pasta)/'quantitativos.sqlite3')) as db:
        return db.execute(sql, args).fetchall()


class ParecerTest(Caso):
    def test_todo_parecer_fica_guardado_com_o_destino(self):
        self.importar('terreo.pdf', TERREO)
        r = self.levantar()
        pareceres = _linhas(self.pasta, 'SELECT result,action,outcome,origin,opinion_json FROM survey_opinions WHERE run_id=?', r['id'])
        self.assertEqual(len(pareceres), 7)
        self.assertTrue(all(p[0] == 'valido' and p[1] == p[2] == 'confirmar' and p[3] == 'regra' for p in pareceres))
        self.assertEqual(json.loads(pareceres[0][4])['resultado'], 'valido')


class BackupAutomaticoTest(unittest.TestCase):
    def test_guarda_as_cinco_ultimas_copias_do_banco(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            pasta = Path(tmp)/'data'
            create_app(pasta)                       # Banco novo: nada para copiar ainda.
            self.assertEqual(storage.auto_backups(pasta), [])
            for _ in range(7):
                app = create_app(pasta)
            copias = storage.auto_backups(pasta)
            self.assertEqual(len(copias), 5)
            with closing(sqlite3.connect(copias[0])) as db:
                self.assertEqual(db.execute('PRAGMA quick_check').fetchone()[0], 'ok')
            status = app.test_client().get('/api/v1/data-status').json
            self.assertEqual([b['name'] for b in status['auto_backups']], [c.name for c in copias])
            self.assertEqual(status['backups'], [])   # O backup completo continua manual.


class QtoTest(Caso):
    def setUp(self):
        super().setUp()
        self.planta = self.importar('terreo.pdf', TERREO)
        self.execucao = self.levantar()
        self.assertEqual(self.post(f'/projects/{self.projeto}/legend-links', dict(itens=[dict(texto='Painel controle', equipamento='SDAI-005')])).status_code, 200)
        self.qto = Path(self.temp.name)/'Levantamento.qto'
        self.setUp_qto()

    def conferir(self, cliente, modo=None):
        previa = cliente.post('/api/v1/projects/import-preview', json=dict(source=str(self.qto)), headers=H)
        self.assertEqual(previa.status_code, 200, previa.json)
        corpo = dict(source=str(self.qto), preview_token=previa.json['preview_token'], **({'modo': modo} if modo else {}))
        return previa.json, cliente.post('/api/v1/projects/import', json=corpo, headers=H)

    def test_outro_computador_recebe_dados_plantas_e_historico(self):
        outra = Path(self.temp.name)/'colega'
        cliente = create_app(outra).test_client()
        previa, r = self.conferir(cliente)
        self.assertEqual((previa['nome'], previa['plantas'], previa['marcacoes'], previa['existe']), ('Levantamento', 1, 7, False))
        self.assertEqual(r.status_code, 200, r.json)
        self.assertEqual((r.json['modo'], r.json['projeto'], r.json['backup']), ('novo', self.projeto, None))
        marcas = cliente.get(f'/api/v1/files/{self.planta}/marks').json
        self.assertEqual(sorted(m['id'] for m in marcas), sorted(m['id'] for m in self.marcas(self.planta)))
        caminho = _linhas(outra, 'SELECT path,sha256 FROM files WHERE id=?', self.planta)[0]
        self.assertTrue(Path(caminho[0]).is_relative_to(outra.resolve()))
        self.assertEqual(storage.digest(caminho[0]), caminho[1])
        self.assertEqual(len(_linhas(outra, 'SELECT 1 FROM survey_opinions')), 7)
        self.assertEqual([tuple(l) for l in _linhas(outra, 'SELECT project_id,chave,category_id FROM legend_links')], [(self.projeto, 'PAINEL CONTROLE', 'SDAI-005')])
        acoes = [a for (a,) in _linhas(outra, 'SELECT action FROM audit WHERE project_id=? ORDER BY id', self.projeto)]
        self.assertEqual(acoes[-1], 'project.import')
        self.assertIn('survey.confirm', acoes)
        # O levantamento importado continua podendo ser desfeito.
        desfeito = cliente.post(f"/api/v1/surveys/{self.execucao['id']}/undo", json=dict(manter_revisadas=False), headers=H)
        self.assertEqual(desfeito.status_code, 200, desfeito.json)
        self.assertEqual(cliente.get(f'/api/v1/files/{self.planta}/marks').json, [])

    def test_repeticoes_do_pavimento_vao_no_arquivo(self):
        r = self.patch(f'/projects/{self.projeto}/floors', dict(pavimento='Térreo', repeticoes=4, intervalo={'de': 2, 'ate': 5}))
        self.assertEqual(r.status_code, 200, r.json)
        self.setUp_qto()
        cliente = create_app(Path(self.temp.name)/'colega').test_client()
        _, r = self.conferir(cliente)
        self.assertEqual(r.status_code, 200, r.json)
        andares = cliente.get(f'/api/v1/projects/{self.projeto}/quantities').json['floors']
        self.assertEqual([(f['pavimento'], f['repeticoes'], f['intervalo']) for f in andares], [('Térreo', 4, {'de': 2, 'ate': 5})])

    def test_projeto_que_ja_existe_pergunta_e_a_copia_nao_mexe_no_original(self):
        previa, sem_escolha = self.conferir(self.cliente)
        self.assertTrue(previa['existe'])
        self.assertEqual(sem_escolha.status_code, 400)
        self.assertIn('substituir ou criar uma cópia', sem_escolha.json['error'])
        _, r = self.conferir(self.cliente, 'copia')
        self.assertEqual(r.status_code, 200, r.json)
        copia = r.json['projeto']
        self.assertNotEqual(copia, self.projeto)
        projetos = {p['id']: p['name'] for p in self.get('/projects').json}
        self.assertEqual(projetos, {self.projeto: 'Levantamento', copia: 'Levantamento (cópia)'})
        arquivo = self.get(f'/projects/{copia}/files').json[0]['id']
        self.assertNotEqual(arquivo, self.planta)
        self.assertEqual([(l['texto'], l['equipamento']) for l in self.get(f'/projects/{copia}/legend-links').json], [('Painel controle', 'SDAI-005')])
        self.assertEqual(len(self.marcas(arquivo)), 7)
        self.assertTrue(set(m['id'] for m in self.marcas(arquivo)).isdisjoint(m['id'] for m in self.marcas(self.planta)))
        # Desfazer a execução copiada apaga só as marcações da cópia.
        execucao = _linhas(self.pasta, 'SELECT id FROM survey_runs WHERE project_id=?', copia)[0][0]
        self.assertNotEqual(execucao, self.execucao['id'])
        self.assertEqual(self.post(f'/surveys/{execucao}/undo', dict(manter_revisadas=False)).status_code, 200)
        self.assertEqual((len(self.marcas(arquivo)), len(self.marcas(self.planta))), (0, 7))

    def test_substituir_volta_ao_que_veio_no_arquivo_com_backup_antes(self):
        marca = self.marcas(self.planta)[0]
        self.mudar(marca, status='rejected')
        _, r = self.conferir(self.cliente, 'substituir')
        self.assertEqual(r.status_code, 200, r.json)
        self.assertTrue(r.json['backup'].startswith('BAUEN-backup-'))
        self.assertEqual(next(m['status'] for m in self.marcas(self.planta) if m['id'] == marca['id']), 'confirmed')
        self.assertEqual(len(self.get('/projects').json), 1)
        self.assertEqual(len(_linhas(self.pasta, "SELECT 1 FROM audit WHERE action='project.import'")), 1)

    def test_previa_vencida_nao_importa(self):
        previa = self.post('/projects/import-preview', dict(source=str(self.qto))).json
        atual = self.get('/projects').json[0]
        self.assertEqual(self.patch(f'/projects/{self.projeto}', dict(version=atual['version'], name='Renomeado')).status_code, 200)
        r = self.post('/projects/import', dict(source=str(self.qto), modo='substituir', preview_token=previa['preview_token']))
        self.assertEqual(r.status_code, 409)
        self.assertEqual(self.get('/projects').json[0]['name'], 'Renomeado')

    def _adulterar(self, mudar):
        with zipfile.ZipFile(self.qto) as z:
            conteudo = {n: z.read(n) for n in z.namelist()}
        manifesto = json.loads(conteudo[project_package.MANIFESTO])
        mudar(manifesto, conteudo)
        conteudo[project_package.MANIFESTO] = json.dumps(manifesto).encode()
        with zipfile.ZipFile(self.qto, 'w') as z:
            for n, dados in conteudo.items():
                z.writestr(n, dados)

    def test_pacote_adulterado_e_recusado_sem_tocar_no_banco(self):
        outro = self.post('/projects', dict(name='Outro')).json['id']
        casos = {
            'linha de outro projeto': lambda m, c: m['tabelas']['symbol_templates'].append(dict(m['tabelas']['symbol_templates'][0], id='f'*32, project_id=outro)),
            'caminho para fora': lambda m, c: (c.update({'files/../../fora.txt': b'x'}), m['arquivos'].append({'caminho': 'files/../../fora.txt', 'tamanho': 1, 'sha256': ''})),
            'original alterado': lambda m, c: c.update({m['arquivos'][0]['caminho']: b'%PDF trocado'}) or m['arquivos'][0].update(tamanho=len(b'%PDF trocado')),
            'formato desconhecido': lambda m, c: m.update(formato='bauen-qto-v9')}
        antes = _linhas(self.pasta, 'SELECT count(*) FROM marks')
        for nome, mudar in casos.items():
            with self.subTest(nome):
                self.setUp_qto()
                self._adulterar(mudar)
                r = self.post('/projects/import-preview', dict(source=str(self.qto)))
                self.assertEqual(r.status_code, 400, r.json)
                with self.assertRaises(project_package.PacoteInvalido):
                    project_package.importar(self.pasta/'quantitativos.sqlite3', self.pasta, self.qto, 'copia')
        self.assertEqual(_linhas(self.pasta, 'SELECT count(*) FROM marks'), antes)
        self.assertEqual([p.name for p in (self.pasta/'files').iterdir() if p.name.startswith('.')], [])

    def test_backup_bak_do_ctrl_s_reabre_como_o_qto(self):
        """Item 34: o .bak é o mesmo pacote, com a hora no nome; reabre pelo Importar projeto."""
        with self.cliente.get(f'/api/v1/projects/{self.projeto}/export?como=bak') as r:
            self.assertEqual(r.status_code, 200)
            self.assertRegex(r.headers['Content-Disposition'], r'Levantamento \d{4}-\d{2}-\d{2} \d{2}h\d{2}\.bak')
            bak = Path(self.temp.name)/'Levantamento.bak'
            bak.write_bytes(r.data)
        self.qto = bak
        previa, r = self.conferir(create_app(Path(self.temp.name)/'outro').test_client())
        self.assertEqual((previa['nome'], previa['marcacoes'], r.status_code), ('Levantamento', 7, 200))
        outro = Path(self.temp.name)/'Levantamento.zip'
        outro.write_bytes(bak.read_bytes())
        self.qto = outro
        r = self.cliente.post('/api/v1/projects/import-preview', json=dict(source=str(outro)), headers=H)
        self.assertEqual(r.status_code, 400)
        self.assertIn('.bak', r.json['error'])

    def test_finalizar_conta_pendentes_e_fica_no_historico(self):
        previa = self.get(f'/projects/{self.projeto}/finalize').json
        confirmadas = sum(m['status'] == 'confirmed' for m in self.marcas(self.planta))
        self.assertEqual((previa['nome'], previa['plantas'], previa['confirmadas'], previa['pendentes']), ('Levantamento', 1, confirmadas, 7-confirmadas))
        self.assertRegex(previa['arquivo'], r'^Levantamento \d{4}-\d{2}-\d{2} \d{2}h\d{2}$')
        marca = self.marcas(self.planta)[0]
        self.patch('/marks', dict(changes=[dict(id=marca['id'], version=marca['version'])], updates=dict(status='pending')))
        r = self.post(f'/projects/{self.projeto}/finalize')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json['pendentes'], previa['pendentes']+(marca['status'] == 'confirmed'))
        registro = _linhas(self.pasta, "SELECT after_json FROM audit WHERE project_id=? AND action='project.finalize'", self.projeto)
        self.assertEqual(len(registro), 1)
        self.assertEqual(json.loads(registro[0][0])['pendentes'], r.json['pendentes'])

    def setUp_qto(self):
        with self.cliente.get(f'/api/v1/projects/{self.projeto}/export') as r:
            self.assertEqual(r.status_code, 200)
            self.assertIn('.qto', r.headers['Content-Disposition'])
            self.qto.write_bytes(r.data)


if __name__ == '__main__':
    unittest.main()
