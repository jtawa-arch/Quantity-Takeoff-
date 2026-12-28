# Arquitetura · BAUEN Quantitativos

## Separação e execução

Aplicação web local em camadas. A interface HTML/CSS/JavaScript consulta uma API HTTP versionada `/api/v1`. Flask implementa validações e operações; Waitress serve em 127.0.0.1. SQLite guarda entidades, classificações e histórico. A base padrão fica na pasta fixa do usuário (`LOCALAPPDATA/BAUEN/Quantitativos` no Windows), com override por `--data-dir` ou `BAUEN_DATA_DIR`. Originais e representações de páginas ficam em uma pasta exclusiva. Sem dependência de um repositório, módulo, banco, chave ou porta do BAUEN Orçamentos.

A primeira versão é um piloto local. Não se disponibiliza o servidor na rede sem uma etapa adicional de identidade, autorização, backup gerenciado e testes de concorrência de múltiplos operadores. A API interna versionada e o JSON de intercâmbio permitem evoluir sem misturar bases.

## Estrutura de arquivos

| Caminho | Responsabilidade |
|---|---|
| `run.py` | Inicialização, porta, abertura do navegador, servidor WSGI |
| `INSTALAR.bat` | Ambiente virtual e dependências Python 3.12 no Windows |
| `INICIAR_BAUEN_QUANTITATIVOS.bat` | Inicialização Windows com erros visíveis |
| `iniciar.sh` | Inicialização Linux/macOS |
| `requirements.txt` | Versões das dependências diretas |
| `bauen/app.py` | Rotas, validações, transações e controle de concorrência |
| `bauen/db.py` | Esquema SQLite, catálogo inicial, IDs e histórico |
| `bauen/scope.py` | Disciplinas em uso; filtro comum das rotas, totais e exportação |
| `bauen/importers.py` | PDF, extração/renderização DXF e adaptador DWG |
| `bauen/symbol_search.py` | Entrada única da busca de símbolos no PDF: escolhe a camada, junta e guarda em cache |
| `bauen/sheet.py`, `bauen/signature.py` | Leitura dos traços da página e busca por assinatura vetorial |
| `bauen/raster_match.py` | Busca por imagem, só onde não há traço vetorial |
| `bauen/cad_search.py`, `bauen/cad_review.py` | Índice dos blocos do DXF; prévia e aplicação da contagem CAD |
| `bauen/labels.py` | Etiqueta ao lado do símbolo: confirma, desempata ou aponta divergência |
| `bauen/settings.py` | Sensibilidade, limiar e quem faz cada etapa do levantamento, por projeto |
| `bauen/survey/` | Levantamento automático em três etapas; ver [a seção dele](#levantamento-automático-v019) |
| `bauen/floors.py` | Pavimento de cada planta: leitura do código do arquivo, nomes, ordem, repetições e intervalo do pavimento tipo |
| `bauen/pavimento_tipo.py` | Pavimento tipo escrito no título da planta ou no carimbo (PDF e DXF): nome, intervalo, vezes e onde estava, como sugestão para o usuário confirmar |
| `bauen/disciplines.py` | Disciplina de cada planta (pasta no painel): leitura do código do arquivo e nomes aceitos |
| `bauen/exports.py` | Resumo confirmado, Excel e contrato JSON |
| `bauen/project_package.py` | Projeto em arquivo `.qto` (ou backup `.bak`, o mesmo pacote): exportar, conferir e importar (novo, cópia ou substituir) |
| `bauen/templates/index.html` | Estrutura da aplicação |
| `bauen/static/styles.css` | Único arquivo de estilo: tokens visuais, componentes e responsividade |
| `bauen/static/app.js` | Entrada ES e inicialização dos módulos da interface |
| `tests/test_app.py` | Testes de integração e gerador de fixture CAD |
| `exemplos/` | PDF original e CAD de teste sintético |
| `requirements-agente.txt`, `INSTALAR_AGENTE.bat` | Pacote do agente de IA, opcional e fora da instalação comum |
| `supabase/` | Servidor: migração das 4 tabelas, funções `ativar` e `ia` e seus testes; ver [a seção dele](#servidor-supabase) |
| `bauen/servidor.py` | Cliente do servidor no app: ativação, token no Gerenciador de Credenciais do Windows, chamadas à função `ia` e a tela IA e ativação |
| `bauen/survey/legenda_ia.py` | Leitor de legenda pela IA do servidor: propõe o equipamento das linhas da legenda que as regras não ligaram, uma chamada por planta; a proposta só vale depois de aprovada pelo usuário |
| `bauen/survey/servidor_ia.py` | Inspetor pela IA do servidor: recortes do `agent.py`, lotes de até 20, revisão dos duvidosos e volta às regras |
| `bauen/survey/ia_simulada.py` | IA simulada: responde no lugar da função `ia`, no mesmo formato, sem rede, sem ativação e sem custo (Inspetor repete as regras; Leitor sugere pelo nome) |
| `scripts/admin.py` | Administração do servidor, na máquina do admin: códigos, computadores, uso e limites |
| `data/` | Gerada em execução; banco, originais e páginas |
| `logs/` | Diagnósticos da instalação Windows |

## Modelo e regras de precisão

- **projects**: identificador UUID, nome, data UTC e configurações do projeto em JSON (`settings`), inclusive quantas vezes cada pavimento se repete (`repeticoes`, `{pavimento: vezes}`) e de qual a qual pavimento ele vale (`intervalos`, `{pavimento: [de, até]}`).
- **files**: projeto, nome original, tipo, SHA-256 do original, caminhos internos, estado, metadados de páginas/layers/conversão e do pavimento tipo lido no título (`pavimento_tipo`), pavimento (`pavimento`) e posição dele (`pavimento_ordem`), e disciplina (`disciplina`, a pasta no painel).
- **catalog**: código externo estável, disciplina, descrição e cor. Itens adicionais recebem códigos CUSTOM.
- **marks**: arquivo, página, coordenadas normalizadas, equipamento, origem, chave determinística CAD ou UUID manual, bloco, layer, atributos, estado, observação e versão.
- **audit**: ação, entidade, antes/depois, data UTC, quem fez (`author`: Usuário, Sistema ou a etapa do levantamento), motivo (`reason`) e execução (`run_id`). Não existe endpoint de edição/exclusão do histórico. Não é um mecanismo de assinatura digital ou identificação de usuários.
- **survey_runs**: cada levantamento automático, com escopo, opções, andamento e resumo em JSON.
- **survey_changes**: o estado anterior de cada ocorrência e amostra que uma execução tocou, para desfazê-la.
- **legend_links**: decisões do usuário sobre linhas da legenda que as regras não ligaram, por projeto e chave da linha: o equipamento aprovado ou NULL (não usar) e a proposta da IA que ele viu. Vale em todos os levantamentos seguintes; cada mudança vai para o Histórico (`legend.decide`) e o .qto leva a tabela.
- **survey_opinions**: todo parecer de uma execução, por candidato: resultado, confiança, origem (regra ou agente), ação do Aprovador e o que aconteceu na gravação (`outcome`), com o parecer e a decisão completos em JSON. Inclui o que não virou ocorrência (já marcado, mudou durante a execução). Desfazer a execução não apaga os pareceres.

**Backup ao abrir.** `storage.auto_backup` copia o banco (API de backup do SQLite, com `quick_check`) para `backups/auto` e mantém as 5 últimas cópias. Só o banco; os originais são imutáveis e conferidos por SHA-256.

**Arquivo `.qto`.** ZIP com `projeto.json` (formato `bauen-qto-v1`: linhas de cada tabela do projeto, equipamentos usados e manifesto com tamanho e SHA-256) e `files/<planta>/`. A importação extrai numa pasta temporária e confere tudo antes do banco: caminhos, tamanhos, hashes e o dono de cada linha (um pacote não consegue gravar em outro projeto). A cópia troca cada identificador (32 hexadecimais) por um novo, também dentro de JSON, caminhos e nomes de recortes. Banco e pastas mudam juntos: se algo falhar, a transação volta e as pastas retornam ao lugar.

**Backup `.bak`.** É o `.qto` com outra extensão e a hora no nome (`GET /projects/:id/export?como=bak`). Na tela, `saving.js` cuida de salvar onde a pessoa escolhe: no Ctrl+S, `showSaveFilePicker` abre antes de qualquer espera, porque o navegador só aceita a janela logo depois da tecla; no Finalizar, duas `showSaveFilePicker` com o mesmo `id` (a segunda abre na pasta da primeira) salvam a planilha e o `.bak` com o mesmo nome. Não é `showDirectoryPicker`, porque o Chrome recusa escolher a Área de Trabalho, Documentos ou Downloads inteiros como pasta. Se a segunda janela pedir um clique novo (`SecurityError`), o diálogo mostra **Salvar backup**. Só então `POST /projects/:id/finalize` grava no Histórico. Sem essas janelas (outro navegador), os arquivos vão para Downloads.

Estados das ocorrências: `pending`, `confirmed`, `rejected`. Todo achado de uma busca fica pendente; só o levantamento automático grava ocorrências já confirmadas, pela política do projeto. Para confirmar é obrigatória uma categoria válida. O total não é editável diretamente: corresponde à soma de uma unidade por ocorrência confirmada, vezes as repetições do pavimento da planta. As demais continuam exportadas em abas separadas.

O banco continua com várias disciplinas em `catalog.discipline`. `scope.py` define as
que estão em uso (hoje, SDAI) e fornece o filtro aplicado por todas as rotas. As
marcações das demais não são alteradas nem somadas: a tela e a exportação informam
apenas quantas são. Para voltar a usar uma disciplina, inclua-a em `ACTIVE`. Com mais
de uma, a interface volta a mostrar a disciplina ao lado do nome do equipamento.

O pavimento pertence ao arquivo, não à página. `floors.py` lê o código do nome, dá a cada
pavimento conhecido uma posição fixa e encaixa os nomes novos entre dois existentes, sem
renumerar os demais. Na tela, `floors.js` cuida da pergunta na importação, do menu da
planta e do arraste; `quantities.js`, do filtro, dos grupos e da matriz, que só redesenham
as contagens já recebidas.

A importação fica em `importing.js` (`importFiles`). Uma planta pergunta o pavimento
(`askFloor`, de `floors.js`). Várias, escolhidas juntas, de uma pasta (`webkitdirectory`, com
as subpastas) ou soltas na janela (pastas lidas por `webkitGetAsEntry`, até 1000 arquivos),
passam por uma lista única: o `GET /projects/<id>/floors` com vários `file` devolve em `files` o
pavimento e a disciplina lidos de cada nome (até `management.MANY_FILES`, 100) e as opções já
com todos os sugeridos. O que não é PDF, DXF ou DWG fica de fora com aviso, e um nome que o
projeto já tem vem desmarcado. As plantas sobem uma a uma pelo mesmo `POST
/projects/<id>/files` (o servidor importa uma por vez), com os pavimentos de nome novo por
último, para que `floors.place` os ponha no fim do prédio. A falha de uma não para as outras e
vai para o resumo; **Parar** (`#busyStop`, no aviso de ocupado) deixa terminar a que está
subindo. A confirmação do pavimento tipo (`confirmTipo`) vem depois, uma de cada vez. Quando o
app ganhar a janela do Tauri, ela precisa deixar o arraste de arquivos chegar à página (no
Tauri 2, `dragDropEnabled: false`).

Um pavimento pode se repetir no prédio (o pavimento tipo). `floors.repeat` guarda as vezes em
`settings.repeticoes` e, se houver, o intervalo em `settings.intervalos`, pelo nome do pavimento
(comparado por `plain`, como no resto do módulo: TIPO A e Tipo A são o mesmo), e `PATCH
/projects/<id>/floors` registra a troca como `floor.repeat`. Com intervalo, as plantas do
pavimento passam para a posição do primeiro pavimento dele (`floors._sequence`: o tipo do 11º ao
20º fica onde estaria o Pavimento 11), e `floors.place` dá essa posição à planta que entra
depois; sem intervalo, o nome conhecido volta à sua posição (Pavimento tipo n = 100000+n).
`counted` (tela) e `exports.payload` (Excel e JSON) deixam cada pavimento com as contagens de uma
vez e multiplicam no total do projeto; as ocorrências não são copiadas, então revisão,
levantamento automático e precisão continuam olhando só a planta única. Na tela, o pavimento
repetido diz sempre quais pavimentos atende, para não ser tomado por um só: o intervalo no
subtítulo, na lista de plantas e no título da planta aberta, e ×N só quando o intervalo não diz
as vezes (`context.js`: `floorSpan`, `floorTimes` e `floorLabel`; a lista de plantas traz
`pavimento_repeticoes` e `pavimento_intervalo` de cada uma). Em `quantities.js`, `numbers` dá os
pavimentos que o tipo atende um a um quando o intervalo tem tantos pavimentos quanto as vezes (o
do 7º ao 10º, ×4, atende o 7, o 8, o 9 e o 10), e `building` põe esses pavimentos na sequência
do prédio, no lugar do tipo, com o nome de pavimento (`Pavimento 8`, ou `Pavimento 1 (Tipo 1)`
quando outra planta já se chama assim). O filtro lista essa sequência, e `state.andar` guarda o
pavimento escolhido (no filtro ou nos botões 7º, 8º… que `served` põe acima da tabela, com uma
frase sobre o que as quantidades são): a planta do tipo uma vez, como `Pavimento 8 (Tipo 1)`.
Escolhido o tipo, sem andar, vale o primeiro pavimento dele. Na lista de todos os pavimentos,
`level` faz desse tipo uma pasta: a linha `Tipo 1`, com o total dos N, e dentro uma linha por
pavimento (`each`: Pavimento 7 a 10, com a mesma planta), fechada até ser aberta; `toggled`
guarda o que o usuário abriu ou fechou. `twice` avisa quando um deles também tem planta própria
ou está em outro tipo; sem isso, o repetido fica num bloco com a linha do total dos N. Na matriz
(`grid`), as colunas são as de `building`: uma por pavimento do tipo, e a dos outros repetidos é
de um pavimento; a coluna Total vem do servidor, que multiplica. No Excel, `exports.served` faz a mesma separação
na aba Por pavimento, e `exports.workbook` acrescenta uma aba por pavimento repetido. A
exportação com `andar` passa por `floors.serves`, que diz os andares de um tipo, e
`exports.payload` conta esse andar uma vez. `floors.rename` troca o nome de um pavimento em todas as plantas
dele, com as vezes e o intervalo, e o `PATCH /projects/<id>/floors` com `nome` faz a troca e a
repetição numa só transação, registrando `floor.rename`.

`pavimento_tipo.py` lê o título na importação: `from_pdf` junta os blocos de texto do PDF, na
folha como ela aparece (`page.rotation_matrix`), e `from_dxf` os TEXT, MTEXT e atributos de
bloco de todas as folhas, aproveitando o DXF que `dxf_import` já abriu. `find` procura títulos de
pavimento tipo depois de `plain` (PLANTA BAIXA - TIPO 1 DO 7° PAVIMENTO ATÉ 10° PAVIMENTO, PAV.
TIPO (2º AO 15º)…) e descarta menções (projeção, “ver planta”), o andar com planta própria e a
legenda; a contagem vem do próprio título ou de um texto curto logo abaixo dele. O título do
carimbo vale como o do desenho: `Item.corner` marca o texto no canto de baixo à direita da folha
(`CORNER`; no DXF, `_corner` usa a área dos textos de cada layout), e a leitura diz em `onde` se
achou no título, no carimbo ou nos dois. Com mais de um título, vale o que diz mais. Qualquer
falha vira “sem sugestão” (`safe`): a leitura nunca impede a importação. O resultado fica em
`metadata.pavimento_tipo`; `floors.js` (`confirmTipo`) mostra o que foi lido e onde para o
usuário confirmar ou corrigir, levando a planta para o pavimento que já atende os mesmos andares,
se houver. **Ler na planta** (`readTipo`) faz o mesmo depois, pelo `GET
/files/<id>/pavimento-tipo`, que lê na hora, e oferece o nome da planta quando o pavimento tem
outro (Pavimento tipo passa a Pavimento tipo 1).

Desenho só de traços cinzas numa planta de equipamentos coloridos é arquitetura (pilar, porta):
`aprender.cinza` recusa ensiná-lo pela marcação à mão ou pelo cadastro, `aprender.perto` prefere o
símbolo colorido ao lado, e o levantamento deixa de fora, com aviso, um desenho cinza aprendido antes.

Cadastrar equipamento aceita o símbolo escolhido na planta aberta (`POST /catalog` com `symbol`).
Um clique vira retângulo por `GET /files/<id>/symbol`, o mesmo encaixe da marcação à mão
(`aprender.perto`). Em planta vetorial, `aprender.conferir` recusa desenho simples demais ou já
guardado para outro equipamento. O desenho aceito entra em `symbol_templates` (origem `amostra`)
do projeto da planta, junto com o equipamento, e vai para o Histórico como `catalog.create`.
Nome com as mesmas palavras de outro, uma lista dentro da outra (`names.parecido`), volta 409 com
`parecido` até o usuário confirmar (`parecido_ok`). `POST /catalog/<id>/merge` junta um equipamento
cadastrado pelo usuário em outro com `db.passar_equipamento` (o mesmo da migração de `JUNTADOS`);
o ponto que já tinha um igual do outro equipamento no mesmo lugar sai da contagem.

A disciplina também pertence ao arquivo. `disciplines.py` lê o trecho do código (SDAI, CFTV,
TEL…); sem trecho e com uma só disciplina em uso, a planta é dela. Plantas de versões
anteriores e de `.qto` antigos são preenchidas assim uma vez; depois, só o usuário muda
(menu ⋯ ou arraste, registrado como `file.discipline`). No painel, cada disciplina é uma
pasta com os grupos de pavimento dentro; quantidades e exportação seguem por pavimento.

O hash do arquivo original bloqueia reimportação idêntica no mesmo projeto. Isso não detecta sobreposição entre revisões ou entre plantas. Uma marcação manual repetida da mesma categoria em até 0,001 da largura/altura normalizada é recusada; inspeção manual continua necessária para sobreposição com candidatos CAD não classificados.

Todas as edições em lote ocorrem em uma transação SQLite. A versão enviada pela interface deve corresponder à do registro. Um conflito cancela o lote inteiro, impedindo perda silenciosa de mudanças de outra aba. A análise é serializada por trabalhador; o detalhe gráfico tem sua própria trava e não compartilha documentos abertos com o motor.

## Pipeline PDF

PyMuPDF renderiza cada página em PNG limitado a 3.600 pixels no maior lado e
extrai textos posicionados. A busca por amostra está em
[Busca em camadas](#busca-em-camadas-v019). Usa coordenadas normalizadas em relação
à página e cobre a folha inteira, salvo quando o operador informa `region`. Novas
amostras são acumulativas e a fusão com o banco preserva decisões anteriores,
inclusive exclusões.

Todo achado de uma busca, de qualquer camada, entra como `pending` com `attrs.score`.
O usuário confirma no item, na seleção ou em "Confirmar todos acima de X%", que usa o
limiar do projeto e deixa de fora os divergentes. A exceção é o Aprovador do
[levantamento automático](#levantamento-automático-v019), que confirma o que é válido e
alcança esse mesmo limiar. Scores não são probabilidades. Legenda e dispositivo podem ter desenho idêntico: marque a legenda
como área excluída.

O frontend principal continua em `static/app.js`. `static/markers.js` concentra a
política pura de visibilidade: calcula a área visível, mantém todos os
pendentes/selecionados e limita somente os demais. Um aviso acompanha qualquer
redução por densidade. A tabela continua filtrando as ocorrências da página
inteira. Pontos manuais e mudanças de estado, equipamento ou observação passam por
uma fila única no navegador (`enqueue`, em `modules/manual.js`): aparecem na tela na
hora e são gravados um de cada vez, na ordem em que foram feitos. Trocar de planta,
desfazer e salvar esperam essa fila; fechar a página com algo por gravar pede
confirmação. Uma mudança recusada volta ao estado anterior na tela. O HTML fica em `templates/index.html`, renderizado
por Flask com `bauen.__version__`; os assets usam a mesma versão na query string.
API, exportação e inicialização importam essa mesma constante.

`evaluation.py` avalia exportações JSON offline com gabaritos completos declarados
por revisor, identificados por SHA-256, página e categoria. Usa correspondência
um a um, distância em pontos PDF e relata TP/FP/FN, precisão/recall/F1 dos candidatos
e dos confirmados. Não altera o motor nem o banco. Ver `docs/AVALIACAO.md`.

## Piloto de aprendizado

O piloto registra retângulos positivos e negativos em PDFs já conferidos. Cada registro preserva projeto, arquivo, página, equipamento, área normalizada e um recorte PNG com margem; a base pode ser exportada em ZIP com manifesto JSON. Ela não participa da contagem atual, não envia dados à internet e não ativa treinamento automático. A função do piloto é reunir evidência suficiente para medir cobertura por equipamento e decidir se um modelo de detecção treinado deve ser incorporado.

Desde a 0.19 o piloto não tem tela própria: o Levantamento automático tomou o lugar dele. As rotas e os exemplos continuam, e **Agentes e limites** oferece o ZIP quando o projeto tem exemplos. O mesmo vale para a leitura por código de `reading_agents.py`, hoje usada só pela API, pelos testes e por `scripts/benchmark_agentes.py`.

## Pipeline CAD

`ezdxf.readfile` e auditoria estrutural; renderização do Model Space pelo backend SVG do ezdxf; extração de INSERT com MINSERT expandido e transformações aninhadas. A matriz de saída do próprio renderizador é usada para associar coordenadas WCS às posições na planta. Atributos dos ancestrais são herdados, com sobrescrita por atributos do filho. Layer 0 herda o layer da inserção.

Contêineres que têm blocos filhos não geram uma unidade adicional, evitando contar contêiner e filhos juntos. Caso a montagem deva ser contada como unidade, o operador a marca manualmente e exclui os filhos. XREFs são avisadas e não abertas. Ciclos/profundidade acima de 24 interrompem a ramificação com aviso. Layouts, proxies e blocos dinâmicos precisam de validação no projeto real.

## Pipeline DWG

Original preservado. Com BAUEN_ODA_PATH, executável externo recebe argumentos de entrada/saída, versão ACAD2018, tipo DXF, recurse 0, audit 1, filtro *.dwg. Executa sem shell e com timeout. O DXF só passa a ready depois de ler, auditar e renderizar. Falhas mantêm awaiting_conversion.

Sem conversor configurado, ou em falha, o operador vincula um DXF externo. A proveniência registra hash e método. A validação de sintaxe DXF não comprova equivalência geométrica ao DWG. O adaptador automático ainda depende de ensaio no ambiente Windows e de DWG real.

## Integração futura

O exportador JSON schema_version 1.0 é um contrato de intercâmbio, não a API do Orçamentos. Códigos externos precisam ser mapeados posteriormente à base de itens do Orçamentos. Nenhum preço, custo, margem, proporção material/mão de obra ou fórmula de orçamento é alterado.

Evolução recomendada: validar CAD reais e converter no Windows; ampliar casos de XREF e blocos dinâmicos; calibrar reconhecimento assistido de símbolos PDF; adicionar identidade/permissões e rede interna; só então implementar importador explícito no Orçamentos, com conferência de unidades/códigos e idempotência.


## Servidor (Supabase)

Tudo roda no computador, menos as chamadas de IA. O Supabase é só o porteiro dessas chamadas e o lugar
das atualizações. Detalhes de publicação e uso: [supabase/README.md](../supabase/README.md).

- **Tabelas:** `computadores` (nome, hash do token, ativo, último uso, versão do app), `codigos_ativacao`
  (hash do código, rótulo, validade, uso), `uso_ia` (uma linha por chamada: etapa, modelo, tokens, custo e
  situação `reservado`/`ok`/`erro`) e `config` (uma linha: modelos e esforço por etapa, preços, limites e
  `ia_habilitada`). RLS ligado e nenhuma policy. Só a service_role acessa, pelas funções SQL
  `ativar_computador`, `ia_autorizar`, `ia_registrar` e `uso_do_mes`.
- **Ativação:** o código tem 12 caracteres (Crockford), é de uso único e tem validade. A função `ativar` gera
  um token de 32 bytes e devolve uma vez. O banco guarda só o SHA-256 do código e do token.
- **Chamada de IA:** `ia_autorizar` confere o token, o `ativo`, a IA ligada, as chamadas por minuto e os
  limites de dia e de mês. Ela roda sob uma trava única (advisory lock) e grava a reserva do pior custo. A
  função monta o prompt no servidor e chama o modelo da etapa, com saída em JSON Schema. O fornecedor vem do
  nome do modelo na `config`: `gemini-…` (padrão, plano grátis, preço zero) ou `claude-…` (pago). Cada
  parecer é conferido, e o que vier fora do formato vira `suspeito`. Depois, `ia_registrar` troca a reserva
  pelo custo real.
- **Código das funções:** a lógica fica em `supabase/functions/_shared/`, sem dependência externa, e é
  testada no Node com banco e modelos simulados. O Gemini é chamado pela API REST (`gemini.ts`); só
  `ia/index.ts` importa o SDK oficial da Anthropic, usado se houver `ANTHROPIC_API_KEY`.
- **No app:** `bauen/servidor.py` só usa a biblioteca padrão. O endereço do projeto é público e fica no
  código (`QTO_SERVIDOR` troca em testes). O token vai para uma credencial genérica do Windows
  (`BAUEN Quantitativos/servidor-ia`, `CredWriteW` por ctypes), nunca para arquivo, banco ou backup. O
  Inspetor `servidor` (`survey/servidor_ia.py`) usa os mesmos recortes e a mesma junção com as regras do
  agente Claude, mas manda só dados (`equipamentos`, `referencias`, `candidatos`); o prompt fica no servidor.
  Duvidosos (suspeito ou confiança abaixo de 70%) vão de novo, para `validador_revisao`, se sobrarem 30 s.
  Recusa do servidor (não ativado, desativado, limites, IA ocupada, sem conexão) vira `Indisponivel`, e o
  Inspetor é refeito por regras com o motivo no resumo. Cada recorte de candidato leva um círculo verde no ponto
  exato (`agent._circular`), e as instruções mandam julgar só o que está dentro dele. Os quase iguais: `signature._decide` separa em
  `report['quase']` os lugares com cobertura ≥ 97% e precisão entre 80% e o corte normal (traço a mais no quadro),
  só no tamanho dos achados; `counter._pdf` os transforma em candidatos com `medidas.quase` e confiança até
  `QUASE_TETO`, onde não há achado de verdade; `validator._quase_iguais` os deixa suspeitos e a IA decide.
  `validator.identico` (vetor, nota, cobertura e precisão ≥ `IDENTICO`, fonte legenda, amostra ou marcação, sem quase nem
  ausente): rejeição da IA vira dúvida em `servidor_ia._descartou_identico` (vai à revisão) e, se ficar, `agent._compor`
  a troca por suspeito, com o motivo da IA e a nota do desenho.
  Marcação à mão vira amostra (`survey/aprender.py`): depois de gravar o ponto, a tela chama
  `POST /api/v1/marks/<id>/amostra`. `aprender.caixa` cresce caixas em volta do clique (`LADOS`) e fica com o maior
  desenho que não muda entre duas caixas seguidas (até 40 pt), usando o `signature.Model` (só a cor do símbolo,
  sem cabos nem pedaços de vizinhos); `_do_clique` separa dois símbolos encostados por uma linha divisória ou um vão.
  A assinatura do desenho (`Model.signature['hash']`) é comparada com as amostras do projeto: igual à do mesmo
  equipamento não guarda; igual à de outro equipamento também não, e a tela avisa. Fica em `symbol_templates` com
  `origin='marcacao'` e `mark_id`; `learned_follow` troca o equipamento da amostra com o do ponto; excluir ou desfazer
  o ponto não apaga a amostra (ela sai em Meus símbolos). Antes de gravar o ponto, `POST /files/<id>/marks` chama `aprender.perto` (o clique ou os traços
  mais próximos, até `RAIO`, coloridos primeiro): achando o símbolo, o ponto vai para o centro dele e outro ponto do mesmo
  equipamento dentro da caixa é recusado com 409, que a tela mostra só como aviso. `POST /files/<id>/clear-marks` (Limpar levantamento da planta) apaga todas as marcações da página, inclusive as
  excluídas, com `mark.delete` por ponto e um `plant.clear`; solta o `mark_id` das amostras aprendidas para elas ficarem, e
  recusa com 409 enquanto houver levantamento na fila ou em andamento. `library.DO_USUARIO` faz o Contador usá-las como as de Meus símbolos. Inspetor e Leitor usam o
  servidor por padrão (`settings.DEFAULTS`); o Claude, pago, fica em `stages.OCULTOS`, fora da tela, e as telas não
  mostram valores. A opção `simulada` (`stages.SIMULADA`, `survey/ia_simulada.py`) passa por `servidor_ia.validar` e
  `legenda_ia.ligar` com `simulada=True`: o mesmo fluxo, com outra versão na marca do cache (respostas simuladas e reais
  não se misturam), origem `agente IA simulada` e o selo "IA simulada" no painel, no resumo e na ocorrência; não conta
  como uso do servidor. Nos testes, `QTO_COFRE=memoria` impede o uso da ativação real do computador. O Leitor de legenda (`survey/legenda_ia.py`, ajuste
  `leitor` do projeto) manda à etapa `legenda` só as linhas que `names.da_legenda` não ligou e que o usuário
  ainda não decidiu. As propostas não são usadas: vão para a nota `etapas.leitor.pendentes` do resumo (com o
  arquivo, a página e a caixa do símbolo, para o recorte na tela) e esperam a aprovação em
  `POST /api/v1/projects/<id>/legend-links`. As decisões ficam em `legend_links`, por linha (chave = texto sem
  acento, em maiúsculas); `runner._decididas` as aplica em todo levantamento, com ou sem IA, e
  `library.da_legenda` liga a linha aprovada ou deixa de fora a recusada. Os pareceres ficam no cache do
  projeto, por pergunta, e não são pedidos de novo. A decisão pode trazer `novo` (nome) em vez de `equipamento`:
  `names.dispositivo` corta o nome antes da instalação, `store.equipamento_novo` cadastra o equipamento no catálogo
  (ou reaproveita um de mesmo nome) e grava `catalog.create` no Histórico. As regras leem a legenda por
  `names.da_legenda`: o texto inteiro e, se não der, só o nome do dispositivo. A tela usa a mesma regra
  (`deviceName` em `survey.js`) para preencher a caixa.

## Gestão, exclusões e dados na v0.11

`management.py` concentra ciclo de vida, zonas e operações de dados;
`cad_review.py` implementa prévia/confirmação CAD. `zones.py` fornece o critério
espacial comum: centro da ocorrência dentro de retângulo normalizado por página.
`storage.py` cuida da pasta fixa, snapshots, manifesto de backup e importação.
`modules/management.js` traz as telas: Gerenciar plantas e projetos, Áreas excluídas e Dados e backup.

A migração adiciona `archived` e `version` a projects, `removed` e `version` a
files e a tabela `exclusion_zones`. IDs e estados existentes não são recriados.
O startup cria backup antes de atualizar um banco legado no mesmo diretório.
Importações de base anterior são copiadas/validadas em uma área temporária e
instaladas somente em um destino vazio; os caminhos dos originais e DXFs são
reajustados. Não há mesclagem ou exclusão definitiva desses dados pela interface.

Criar/editar zona exige prévia assinada do impacto. Ao aplicar, marcações ativas
internas passam a rejected com incremento de versão e auditoria. O filtro comum
é aplicado antes de persistir resultados vetoriais/raster, modelos salvos e
nomenclatura; criação, edição e restauração de marcas também respeitam a zona.
A operação é explícita e transacional. Remover zona preserva exclusões anteriores.

A prévia CAD consulta a visibilidade no DXF original, inclusive entidades e
ancestrais invisíveis. Recebe seleção de bloco/layer e retorna os elegíveis e os
contadores de exclusão/reabertura. A aplicação exige uma assinatura da seleção,
versões, coordenadas, áreas e hash do original. Ambas as fases revalidam o arquivo.
Confirmados inválidos só voltam a pendentes após aplicação explícita da revisão.

Um RLock de requisições da API impede concorrência entre alterações, backups e
importações neste processo. O backup usa SQLite backup API e inclui todos os
arquivos persistidos; não copia WAL/SHM como se fossem um banco independente e
não aninha backups anteriores. O manifesto confere SHA-256 e tamanho por entrada.
A leitura de ZIP rejeita travessia de diretórios, aliases, symlinks, entradas
repetidas, caminhos fora de files e divergências de integridade.

O aplicativo continua sendo local. A v0.13 implementa tarefas com progresso e
libera o visualizador durante os cálculos, conforme a seção de execução abaixo.


## Busca em camadas (v0.19)

A busca roda no servidor local, na fila de tarefas, e não no navegador. A folha lida,
os índices e os resultados ficam no processo e em `cache/`, e servem a todas as abas.

| Camada | Quando entra | Como compara |
|---|---|---|
| Blocos (`cad_search.py`) | DXF, ou DWG convertido | Nome verdadeiro do bloco, resumo do desenho e atributos |
| Assinatura (`signature.py`) | PDF com traços | Junções entre traços, conferidas nos dois sentidos |
| Imagem (`raster_match.py`) | Folha escaneada, figura embutida ou amostra sem traços suficientes | Correlação cruzada normalizada em pirâmide |

**Blocos.** A importação já guarda um índice por SHA-256: nome verdadeiro (cópias de
bloco dinâmico e de referência ligada incluídas), resumo do desenho, tamanho,
visibilidade de cada inserção e textos curtos. Mesmo nome vale 100%; outro nome com o
mesmo desenho, 93%; atributos diferentes descontam.

**Assinatura.** `sheet.py` transforma a página em segmentos e arcos na posição exibida,
sem traços repetidos, e guarda em memória. Cada junção da amostra (razão dos
comprimentos e ângulo, que não mudam com escala e rotação) aponta, pelo índice da
folha, onde o símbolo pode estar. Cada lugar é conferido nos dois sentidos: o que
falta da amostra (`coverage`) e o que sobra no local (`precision`). Símbolos com
poucas junções só são aceitos em tamanho próximo, de 80% a 125%; os característicos,
de 40% a 260%, o que permite usar a legenda como amostra.

**Imagem.** A folha é desenhada uma vez em tons de cinza, binarizada e comparada em
blocos nos quatro giros. A correlação percorre a imagem reduzida; só os candidatos
passam à resolução cheia. Sobreposições são eliminadas pelo maior valor.

Resultados ficam em `cache/busca`, com chave formada por planta, amostra, região,
sensibilidade e versão do código da busca. Apagar `cache/` só custa tempo: tudo é
refeito na próxima busca. O backup não inclui essa pasta.

`labels.py` usa os textos do PDF ou do DXF. A etiqueta ao lado da amostra dá o padrão
(TM1 vira TM#). Mesmo padrão soma pontos, etiqueta ausente desconta, e etiqueta ligada
a outro equipamento nas regras do projeto marca o achado como divergente.


## Levantamento automático (v0.19)

Três etapas independentes, ligadas só pelo contrato JSON de `contracts.py`:

```
planta + biblioteca → Contador → candidatos → Inspetor → pareceres → Aprovador → decisões → banco
```

| Arquivo em `bauen/survey/` | Responsabilidade |
|---|---|
| `contracts.py` | Entradas e registros com tipo e versão; limites de tempo e de custo |
| `stages.py` | `ADAPTADORES`: as implementações de cada etapa e a volta para as regras |
| `legend.py`, `names.py` | Legenda, notas, carimbo e escala da prancha; do texto da legenda ao equipamento do catálogo |
| `library.py` | Biblioteca do projeto: amostras, legendas e blocos já classificados |
| `counter.py` | Contador por regras, sobre a busca em camadas |
| `references.py` | Último recurso do Contador: comparação com as Referências; nunca confirma |
| `validator.py` | Inspetor por regras (chave `validador` nos dados) |
| `agent.py` | Inspetor por agente de IA |
| `confirmer.py` | Aprovador: limiar do projeto (chave `confirmador` nos dados) |
| `runner.py` | Fila em segundo plano, andamento, cancelamento e retomada |
| `store.py` | Leitura do projeto, conciliação com o que já existe, gravação, resumo e desfazer |
| `routes.py` | Rotas |

**Execução.** Um trabalhador por processo, separado da fila das buscas. A trava dos dados
só é usada para ler o projeto, no começo, e para gravar, no fim, em uma transação única.
A trava do motor é solta entre uma planta e outra, e durante toda a espera de um agente
pela rede. Cancelar, falhar ou fechar o programa não deixa nada gravado. Ao abrir, o que
estava rodando vira `interrupted`; ao continuar, o já calculado volta do cache.

**Decisões do usuário.** Ponto manual, ou com qualquer ação do usuário no histórico, não é
alterado. O candidato que cai nele é rejeitado como já marcado e só entra na conta do
resumo. Ocorrências automáticas sem decisão são reavaliadas. Na gravação, a versão de cada
marcação é conferida: a que mudou durante a execução fica como o usuário deixou.

**Desfazer.** `survey_changes` guarda o registro anterior, ou nada quando a execução o
criou. Desfazer restaura ou apaga, com evento próprio no histórico; o que mudou depois fica,
se o usuário preferir.

### Trocar uma etapa por um agente

1. Escreva uma função com a mesma assinatura da etapa, mais `limites` no fim. Chame
   `limites.confere(custo_maximo)` antes de cada chamada paga e `limites.registra(custo)`
   depois.
2. Devolva registros criados com `contracts.registro`, com `origem='agente NOME'`.
3. Inclua uma linha em `stages.ADAPTADORES`, com `agente=True`.

A opção aparece sozinha em "Agentes e limites" e o projeto passa a aceitá-la. `stages.executar`
confere o contrato. Se o agente falhar, passar do limite ou responder fora do formato, a
etapa é refeita por regras e o resumo avisa. Com agente no Contador, o limite vale para cada
planta; nas outras etapas, para a execução.

**Agente do Inspetor.** `agent.py` usa o pacote oficial `anthropic`, importado só quando o
agente é escolhido. As regras rodam antes e decidem os fatos (já marcado, repetido); o
agente responde apenas se o desenho é aquele equipamento. Vão para o serviço recortes em
volta dos candidatos, os símbolos da biblioteca, o texto ao lado e os nomes dos
equipamentos. Não vão a prancha inteira, o nome do projeto nem o dos arquivos. O pacote lê a
credencial no servidor; ela não passa pela tela, pelo banco nem pelo backup. Se o serviço
recusar um pedido, o modelo de reserva dele responde. As respostas ficam em cache, para não
pagar duas vezes pelo mesmo recorte.


## Leitura integrada de família TM v0.12.1

`code_ocr.py` segmenta códigos curtos em máscaras de cor, incluindo orientações
horizontal e vertical, e usa somente o reconhecedor local RapidOCR. Os modelos
estão no wheel fixado; a rotina não chama visualização ou baixa fontes. Renderiza
tiles com sobreposição a 6 pixels/pt, limita tiles/recortes e informa análise
parcial. A cor magenta é uma opção explícita, não uma interpretação de disciplina.
Contornos são extraídos de forma independente das letras, com reparo conservador
de falhas de pintura causadas por linhas cruzadas.

`symbol_text.py` associa códigos a contornos por proximidade, impede que dois
códigos usem um mesmo contorno sem declarar ambiguidade, identifica registros
anteriores e mantém a prévia em cache temporário. Todas as gravações são em
transação, com verificação do estado original e auditoria por registro. Não há
mudança de esquema; os atributos adicionais usam o JSON já existente.


## Interface e execução na v0.13

`static/app.js` é o ponto de inicialização ES. `modules/context.js` guarda estado e
utilitários compartilhados. `registry.js` conecta ações nomeadas; cada módulo
registra suas funções e instala seus controles uma vez, sem sobrescrever handlers.
Os módulos separam projetos, importação de plantas (`importing.js`), backup `.bak` e Finalizar (`saving.js`), diálogos, busca, revisão, visualizador, espaço de
trabalho, marcação/histórico, navegação, acervo, nomenclatura, comandos, gestão,
símbolo + texto, tarefas e levantamento automático (`survey.js`). Os arquivos são servidos localmente, sem bundler ou CDN.

**Cada ação tem um lugar só na tela.** Os botões de menu são declarados em
`templates/index.html`; o módulo da ação só liga o botão. Ctrl+K não é um segundo lugar:
a lista em `commands.js` aciona o mesmo botão, com o mesmo nome, ou chama a função de uma
ação que só tem atalho. Uma janela não repete o botão de outra: ela diz onde a ação fica.
Ferramenta que precisa de planta chama `requestPlant`, que avisa e abre Projetos e arquivos.
`tests/test_menus_ui.js` confere os menus; ao incluir uma ação, atualize a lista nele.

`static/styles.css` é o único arquivo de estilo, também usado pelo banco de
referências. Cores e medidas são variáveis no topo do arquivo; os componentes só
usam essas variáveis. Os ícones Lucide ficam declarados uma vez no início de
`templates/index.html` e são reaproveitados com `<use>`; nos módulos, use
`icon('nome')` de `context.js`. As larguras de 1200 e 1000 px também aparecem no
JavaScript (painéis acoplados ou sobrepostos) e precisam mudar nos dois lugares.

`tasks.py` mantém uma fila limitada e um trabalhador daemon por instância Flask.
Ele usa o mesmo contexto de requisição, guardas e validações das rotas normais.
Durante o cálculo, `analysis_compute` libera a trava de dados; antes de gravar,
retoma a trava e compara projetos, arquivos, marcações, áreas, amostras, regras e
catálogo. Mudanças impedem aplicar um cálculo baseado em estado antigo. A busca de
símbolos usa `strict=False`: ela só depende do PDF, conferido pelo SHA-256, e
concilia os achados com as marcações e áreas do momento da gravação. A biblioteca
calcula todos os modelos antes de abrir sua única transação de gravação.

`partial(pontos)` publica achados provisórios. A tela os recebe na consulta da tarefa,
desenha em `#foundMarkers` e os descarta quando chega o resultado gravado.

O detalhe gráfico mantém sua trava/cache própria. Documentos PyMuPDF são abertos
por operação e não são compartilhados entre threads. As tarefas são locais e
voláteis; não constituem fila durável ou infraestrutura para uso em rede.

As imagens de referência (Referências) vêm em `bauen/referencias` (manifesto e PNGs, fora de
`static`, então a página não as serve) e `db.referencias` as grava na tabela `reference_symbols`
na instalação. `survey/references.py` lê do banco (`references.usar(dbpath)` em `create_app`) e,
sem banco, da pasta. Não há botão nem página de Referências: elas servem ao último recurso do
Contador e de exemplo para a IA. `db.JUNTADOS` junta equipamentos do catálogo: o Módulo relé
(SDAI-009) virou o Módulo de comando (SDAI-008); `db.juntar` passa marcações, amostras, regras e
legenda para o que ficou, na instalação e ao importar um .qto antigo, e grava `catalog.merge`. A pasta opcional `biblioteca_pranchas`, com manifesto,
originais e prévias, é distribuída num ZIP separado. Ausência do complemento resulta
em lista vazia, sem impedir a importação de arquivos do usuário.

## Consolidação de precisão 0.12 + 0.13 (v0.13.1)

`quality.py` conecta o avaliador existente às rotas de gabaritos e relatórios.
`modules/quality.js` traz a janela Precisão (sensibilidade, limiar e gabarito), a seleção de escopos,
a avaliação por tarefas e a inspeção de erros no visualizador. A navegação para
uma posição muda apenas a vista e desenha um guia; nenhuma marcação é criada.

`quality_ground_truth` guarda JSON canônico e hash da referência com proprietário,
nome e data. `quality_runs` guarda o gabarito usado, snapshot JSON das previsões,
seu hash, nome, data e relatório. Os registros não têm rotas de edição/exclusão.
A migração é aditiva e a inicialização faz backup antes de criar essas tabelas
em uma base anterior. O mecanismo de backup/restauração existente inclui os dados.

A criação de gabaritos usa `make_ground_truth`; a importação usa validação de
formato/escopos/coordenadas. A medição chama o mesmo `evaluate` usado pela CLI,
sem ajustes automáticos de limiar ou treinamento. As novas tabelas participam
da assinatura que detecta alterações durante um cálculo em segundo plano.

A interface pede um projeto separado para o motor e uma declaração de
independência. PDFs são cruzados por SHA-256/página/categoria/dimensões. Uma
referência manual declarada completa continua dependendo da revisão humana;
o banco registra a declaração e sua proveniência, sem certificá-la.
