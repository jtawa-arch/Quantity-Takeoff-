# Histórico de alterações

## 0.19.0 — Fase SDAI

- **Uma disciplina em uso: SDAI.** Catálogo, equipamento ativo, cadastro, amostras, referências, quantitativo e exportação mostram só itens de SDAI. O campo de disciplina continua no banco; para incluir outra, acrescente-a em `bauen/scope.py`.
- Marcações de outras disciplinas continuam guardadas, sem alteração. Elas saem da tela e dos totais, e a tela e o Excel informam quantas são.
- Símbolo + texto: cada etiqueta, como TM#, aponta para um equipamento de SDAI escolhido no projeto. A contagem de pontos RJ45 continua no código para quando telecom voltar.
- **Buscar iguais em camadas.** No DXF, compara nome e atributos do bloco. No PDF vetorial, compara os traços por uma assinatura que não depende de escala nem de rotação. A imagem só entra onde não há traço, como em folha escaneada. Na planta Ourânia Térreo, medida com as duas versões na mesma condição, a busca caiu de 11 a 43 s, conforme o símbolo, para 1,1 s na primeira busca da planta e 0,1 s nas seguintes.
- Os achados aparecem na planta enquanto a busca roda. Dá para limitar a busca à área visível ou a uma região desenhada e cancelar sem gravar nada. Repetir a mesma busca usa o resultado guardado.
- **Nada entra confirmado.** Todo achado automático fica pendente, com a semelhança em %. **Confirmar todos acima de X%**, em Ocorrências, confirma de uma vez, e Ctrl+Z desfaz. Sensibilidade e limiar ficam guardados em cada projeto.
- Opção **Símbolo + texto** na busca: a etiqueta ao lado, como TM1 ou DF-012, confirma ou desempata o achado. Etiqueta de outro equipamento deixa o achado como Divergente.
- Marcar ou confirmar durante a busca não descarta mais o resultado. Os achados são conciliados com o levantamento no momento de gravar.
- O projeto guarda suas configurações em uma coluna nova do banco. O backup automático é criado antes da mudança, na primeira abertura.
- **Ocorrências com a lista inteira à vista.** As ações ficam em uma barra de 56 px no rodapé do painel, que só aparece quando há seleção e não cobre nenhum item: Confirmar, Excluir, ⋯ (Reabrir, Observação, Aplicar equipamento ativo e Detalhes) e ×. Cada item ocupa duas linhas: nome e estado, e abaixo a origem.
- Teclado na lista: ↑ e ↓ percorrem, C confirma, Del exclui, Esc limpa a seleção e Shift + clique seleciona um intervalo. O alvo de cada item centraliza o ponto na planta e o destaca com um anel.
- Confirmar não abre mais uma janela de confirmação; Ctrl+Z desfaz. A mudança aparece na hora e é gravada em ordem. Se o servidor recusar, a marcação volta ao estado anterior, selecionada.
- Dois cliques seguidos com o botão do meio do mouse encaixam a planta inteira na tela, como o botão Ajustar.
- **Plantas por pavimento.** Ao importar, o sistema lê o pavimento no código do arquivo (TER, PV1, SS1, COB…) e pede a confirmação. Em Projetos e arquivos, as plantas ficam em grupos recolhíveis, com a quantidade de cada um. Para trocar, arraste a planta ou use o menu ⋯ dela.
- **Quantidades por pavimento**, com subtotal em cada grupo e o total do projeto no fim. Um filtro mostra um pavimento só, e uma matriz cruza equipamentos e pavimentos.
- Exportar segue o filtro. O Excel ganhou a aba **Por pavimento** e a coluna Pavimento nas ocorrências; o JSON traz os mesmos dados. Projeto sem pavimento definido continua com as abas de antes.
- As plantas já importadas recebem o pavimento lido do nome do arquivo na primeira abertura, depois do backup automático. A mudança fica no histórico.
- **Pavimento tipo com repetições (S15).** O botão ×N ao lado do filtro de Quantidades diz de qual a qual pavimento o tipo vale e quantas vezes conta. Na importação, o título da planta e o carimbo (“PLANTA BAIXA - TIPO 1 DO 7° PAVIMENTO ATÉ 10° PAVIMENTO”) são lidos para você confirmar ou corrigir; **Ler na planta** faz o mesmo nas plantas já importadas. O tipo entra na sequência do prédio, no lugar do primeiro pavimento dele. No filtro, ele vira os pavimentos que atende (Pavimento 7 a 10), cada um com a planta do tipo contada uma vez; em Todos os pavimentos, é uma pasta (Tipo 1) com esses pavimentos, e na matriz cada um tem a sua coluna. O total do projeto e a exportação contam todos. O Excel separa cada pavimento na aba Por pavimento e dá uma aba a cada repetido; exportar um pavimento só conta a planta uma vez.
- **Backup do levantamento em .bak (item 34).** **Ctrl+S** agora também salva o backup `.bak` do projeto, onde você escolher. O botão **Finalizar**, no lugar de Exportar, salva a planilha e o `.bak` com o mesmo nome, pela janela Salvar como do Windows (uma para cada, na mesma pasta, em qualquer lugar); antes, avisa se ainda há pontos para revisar, e a finalização fica no Histórico com os totais. O `.bak` é o mesmo pacote do `.qto` e reabre em **Importar projeto (.qto ou .bak)**, como cópia ou substituindo o projeto. Sem a janela de salvar do navegador, os arquivos vão para Downloads. Só o Excel de um pavimento e o JSON ficam na seta ao lado de Finalizar.
- **Importar várias plantas de uma vez (S27).** **Importar plantas** aceita vários arquivos; o botão da pasta, ao lado, traz uma pasta inteira com as subpastas; e dá para arrastar arquivos ou pastas para a janela. Várias plantas chegam numa lista única, com o pavimento (e a disciplina, quando há mais de uma) lido do nome de cada arquivo, para corrigir antes de importar. O que já está no projeto vem desmarcado, e o que não é PDF, DXF ou DWG fica de fora com aviso. As plantas entram uma depois da outra, com o andamento e **Parar depois desta planta**; no fim, um resumo diz o que não entrou e por quê, e cada pavimento tipo lido no título é confirmado em seguida. Uma planta só continua perguntando o pavimento como antes. Até 100 plantas por vez.
- **Levantamento automático**, um botão novo na barra da planta. O sistema lê a legenda, conta os equipamentos de SDAI da planta aberta, de um pavimento ou do projeto inteiro e separa o que precisa de revisão. Roda em segundo plano, pode ser cancelado sem gravar nada e continua de onde parou se a página recarregar ou o programa fechar.
- São três etapas: o **Contador** encontra, o **Inspetor** confere cada achado e diz o motivo, e o **Aprovador** confirma só o que é válido e passa do limiar do projeto (90% de início). O resto vai para o filtro **Para revisar**, do menos ao mais confiável, com o motivo. O que o Inspetor rejeita fica no filtro **Rejeitados**, fora da contagem.
- O Contador usa a legenda de cada prancha, as amostras de Meus símbolos, os blocos que você já classificou e as etiquetas. Sem legenda nem amostras, as Referências só sugerem, e tudo vai para revisão. Áreas excluídas, legenda, notas e carimbo não contam. Os símbolos lidos da legenda entram em Meus símbolos.
- O Inspetor aponta ponto repetido ou em cima de outro, desenho mais parecido com outro equipamento, etiqueta que diz outra coisa, ponto fora da área da planta, mais de uma central no projeto e acionador sem avisador a até 5 metros.
- **O que você decidiu não muda.** Marcações manuais e pontos que você confirmou, excluiu ou alterou ficam como estão. Cada levantamento pode ser desfeito inteiro, pelo resumo dele.
- O resumo mostra, por pavimento, confirmados, para revisar, rejeitados e a diferença para o levantamento anterior, além do que está na legenda e não tem equipamento no catálogo.
- Cada ocorrência tem um selo de origem: **Manual**, **Automático** ou **Validado por IA**. O Histórico diz quem fez e por quê. O Excel ganhou Levantamento, Confiança e Motivo nas ocorrências, e Quem e Motivo no histórico.
- **Agente de IA no Inspetor, opcional e desligado.** Quando escolhido no projeto, o Claude olha o recorte de cada achado. Usa um serviço externo e pago, com limite de tempo e de custo por execução; se falhar ou passar do limite, as regras fazem a etapa. O pacote se instala à parte, com `INSTALAR_AGENTE.bat`. Foi testado com um serviço simulado, ainda não com o real.
- O banco ganhou as tabelas dos levantamentos e as colunas de autor e motivo no histórico, depois do backup automático. Nada do que já existia muda.
- Correção no DXF: blocos em um layer que falta na tabela de layers do arquivo eram ignorados como ocultos. Agora contam.
- **Menus reorganizados: cada ação em um único lugar**, conforme o inventário em `docs/INVENTARIO_ACOES_v0.19.md`.
  - A barra da planta fica com Navegar, Marcar, Selecionar, Levantamento automático e Ferramentas. Ferramentas tem três grupos: **Busca** (Buscar iguais, Símbolo + texto, Precisão, Áreas excluídas), **Biblioteca** (Meus símbolos, Referências, Cadastrar equipamento) e **Arquivo** (Gerenciar plantas e projetos, Detalhes do arquivo).
  - O menu da esquerda fica com Projetos e arquivos, que agora abre e fecha o painel, e Ajuda.
  - **Precisão** reúne a sensibilidade, o limiar e a medição com gabarito. As outras janelas só mostram os valores.
  - **Símbolo + texto** também confere os pontos já marcados, no lugar de Validar textos.
  - **Gerenciar plantas e projetos** é uma janela só, com duas abas.
  - Saíram da tela Agentes da prancha e Piloto IA, cujo papel é do Levantamento automático; os exemplos já salvos continuam no projeto e podem ser baixados em Agentes e limites. Saíram também os botões repetidos: Trocar equipamento ativo, Excluir ponto (ficam E e Del), Salvar (fica Ctrl+S) e o segundo botão de Ajuda.
  - "Planta" é o único nome usado na tela. O acervo opcional aparece como Importar do acervo, só quando instalado.
  - Ctrl+K usa os mesmos nomes do menu e encontra a ação por qualquer palavra.
- O catálogo não aceita mais dois equipamentos com o mesmo nome. Detalhes do arquivo descreve a busca atual nas novas importações.

## 0.18.0 — Visual Bauen HUB

- Visual claro em todo o sistema: menu lateral de ícones, cabeçalho com seletor de projeto e busca de ações, e título da planta com os totais do projeto.
- Quantidades em tabela: subtotal por disciplina, colunas de confirmados e pendentes e total do projeto sempre visível. Itens sem equipamento definido aparecem como "Sem classificação"; antes ficavam em uma linha sem nome.
- Estados das ocorrências em selos: Confirmado, Pendente, Excluído e Divergente, este quando símbolo e texto indicam equipamentos diferentes.
- Um único arquivo de estilo substitui os dois anteriores, com menos da metade do tamanho. Ícones Lucide embutidos, sem dependência nova.
- O tema escuro saiu. Tamanho do texto, backup e ajuda ficam no botão BQ, no canto superior direito.
- O painel de resultados abre com 340 px, em vez de 278 px. Larguras já ajustadas pelo usuário continuam valendo.
- Banco de referências com o mesmo visual. A busca e o filtro por disciplina dessa página voltaram a funcionar; a política de segurança do servidor bloqueava o script.
- Regras de contagem, banco de dados e exportações não mudaram.

## 0.17.6 — Lista de plantas

- Cartões acompanham a altura do nome do arquivo, com quebra de linha e contagem de páginas legível.
- A roda percorre a lista. Shift + roda abre a planta anterior ou seguinte e mantém a planta ativa visível.

## 0.17.5 — Reconhecimento e diagnóstico do levantamento

- Contornos vetoriais compostos e concêntricos, com rebusca de geometria junto a códigos sem contorno primário.
- Caixa e origem do contorno registradas na evidência. Candidatos próximos com caixas separadas permanecem independentes.
- Testes de rotação, recorte, zoom de detalhe e contagem sintética de TM1, TM2 e TM3.
- Diagnóstico por etapa e comparação reproduzível na prancha HSBC.

## 0.17.0 — Workspace profissional

- Abas de plantas com restauração de página e zoom na sessão; fechar não apaga arquivo.
- Painel esquerdo acoplado e redimensionável em telas largas; direito preserva centro da planta ao recolher.
- Marcadores com estilo, tamanho, rótulos opcionais e distinção de estados.
- Tela cheia nativa com fallback interno.
- Motor 0.16 e instalador Store preservados. Testes de módulos e marcadores aprovados; navegador real bloqueado pelo ambiente de teste.

## 0.16.0 — candidato para demonstração

- Agendamento OCR espacial e prioridade por contornos independentes.
- Recuperação gráfica com texto nativo confiável e reserva de contornos por associação inequívoca.
- Filtro de coordenadas OCR na região selecionada.
- Três testes unitários de agendamento aprovados; suíte integrada e precisão de campo não verificadas.


## 0.15.0 — 30/11/2026 · recuperação gráfica

- Segunda passagem por moldes de códigos de alta confiança aprendidos na própria página.
- Orçamento de OCR por região e orientação, sem interromper as últimas regiões.
- Recortes adaptativos para ampliar cobertura de busca detalhada.
- Evidência gráfica recuperada sempre pendente; OCR nativo preservado.
- Teste isolado em PDF HSBC com candidatos históricos, não gabarito humano.

## 0.13.1 — 27/11/2026 · consolidação dos objetivos 0.12 + 0.13

- Bancada de precisão integrada em Ferramentas e Ctrl+K. Seleção de páginas e
  equipamentos completos, identificação do revisor e declaração de revisão.
- Gabaritos imutáveis, com SHA-256, reutilização/importação e exportação JSON.
  Detecções automáticas só entram na referência mediante declaração explícita
  de conferência individual e de omissões; pendências impedem congelar o escopo.
- Avaliação de um projeto separado, sem reaproveitar posições da referência.
  Associação um a um, TP/FP/FN, precisão/recall/F1 e distinção entre motor bruto
  e levantamento já revisado. Previsões modificadas/descartadas exigem etapa revisada.
- Snapshots persistidos das previsões e resultados; relatório Excel e JSON com
  gabarito e previsões para reprodução. Inspeção de FP/omissões no visualizador.
- Avaliação usa as tarefas em segundo plano da 0.13, com cancelamento antes de
  gravar e revalidação do estado do banco. Backup/restauração inclui os novos dados.
- Migração aditiva com backup anterior para bases da 0.13.0, preservando projetos,
  marcações, áreas e histórico. Não há ajuste de limiares nem troca de modelo OCR.
- Regressão sintética de três páginas valida rotações 0/90/180/270, agrupamento
  dos traços e rejeição de distratores. Resultado é teste de software, sem alegação
  de gabarito humano ou precisão de campo.
- Referência humana real pendente de identificação pelo usuário, que informou
  possuir levantamento conferido. A criação de duas ou três pranchas completas
  depende dessa revisão; o aplicativo já contém o fluxo para registrá-la.


## 0.13.0 — 26/11/2026

- Buscas por amostra, biblioteca, nomenclatura e símbolo + texto podem rodar como
  tarefas locais, com fila limitada, etapas de progresso e cancelamento cooperativo.
- Navegação, imagens da planta e detalhe do zoom deixam de aguardar a busca.
  A trava de dados é liberada durante o cálculo e retomada antes da gravação;
  alterações no levantamento invalidam o resultado antigo com HTTP 409.
- Aplicação de várias amostras torna-se uma transação única, depois de todos os
  cálculos. Cancelar durante o cálculo não deixa metade da biblioteca gravada.
- Painel discreto de progresso; a interface continua disponível. Recarregar a aba
  recupera a tarefa pelo ID sem reenviar a operação. Reiniciar o servidor encerra
  tarefas e prévias que estavam em memória.
- Frontend convertido em módulos ES com estado compartilhado explícito, registro
  de ações e um único ponto de inicialização. Removidas sobrescritas dos controles.
- Documentação da API e arquitetura atualizada; guias antigos consolidados aqui.
- Referências de símbolos têm uma pasta única. Acervo de 32 PDFs é opcional e
  distribuído separadamente; não é necessário para importar as próprias plantas.
- Prévia TM com filtro visual por código e opção de exibir contornos sem código,
  sem transformar esses contornos em marcações.
- Mantidas a leitura TM1/TM2/TM3, prévia, descartes, áreas, revisão e exportação
  da 0.12.1. O algoritmo de reconhecimento permanece o mesmo; esta entrega não
  representa um novo modelo de IA nem comprova aumento de precisão.


## 0.12.1 — 26/11/2026

- Busca integrada de família TM1/TM2/TM3, em vez de depender de repetir o
  exemplar selecionado. Códigos desenhados como vetores são renderizados em
  recortes maiores e separados dos ícones antes do reconhecimento.
- OCR local com RapidOCR/ONNX Runtime, instalado pelas dependências. Modelos
  pré-treinados do pacote, sem serviço externo e sem treino BAUEN.
- Associação independente com contornos compactos próximos. A prévia separa
  símbolo + texto, somente texto, ambiguidades e contornos sem código legível.
- Prévia obrigatória, inspeção no visualizador e gravação apenas como pendências.
  Prévia vinculada às versões das marcações, áreas, arquivo e regras; expira em
  15 minutos. Original alterado impede gravação.
- Reaproveita registros existentes, preserva descartes e categorias incompatíveis,
  sem transformar TM2 em duas posições. Montagem permanece genérica a revisar.
- Exportações JSON/Excel mostram posições e RJ45 separados por código.
- Fluxo aparece diretamente para equipamentos de posições TELECOM e no diálogo
  de busca por amostra. Novo teste de navegador executa OCR real e exportação.
- Caso HSBC recebido incluído como regressão, com relatório bruto. Os resultados
  são candidatos e não um gabarito exaustivo certificado da prancha.

## 0.12.0 — 26/11/2026

- Novo `geometric_match.py`: primitivas independentes da ordem, direção e
  agrupamento dos paths; linhas, retângulos, quads, curvas Bézier e fechamento
  implícito de contornos. Distingue preenchimentos e descarta pintura invisível.
- Rotação contínua inferida das âncoras e escala de 0,80 a 1,25; conferência
  geométrica por associação um a um, cobertura por quantidade e comprimento.
- Comparação dos traços extras no interior do símbolo reduz confusão entre
  contornos parecidos. Conflitos vetoriais completos impedem a imagem de
  reintroduzir aquele candidato. Símbolos bitmap continuam usando imagem.
- Conexões retas colineares partidas no PDF podem ser retiradas da amostra e do
  contexto; diâmetros ligados a um contorno curvo são preservados.
- A biblioteca de símbolos reaproveita a nova geometria e considera dimensões
  físicas na fusão entre folhas de tamanhos diferentes.
- Candidatos guardam motor, rotação, escala, quantidade de traços e erro geométrico
  no banco/exportação JSON. A UI chama o score de semelhança, sem probabilidade.
- Limites de propostas/ocorrências são informados no diagnóstico e na interface.
  Hipóteses rotacionadas, escaladas, parciais ou minimalistas exigem revisão.
- Comparação repetível com a v0.11, caso sintético com distratores e um recorte real
  inspecionado visualmente pelo assistente. São casos de desenvolvimento;
  ainda faltam gabaritos completos certificados por uma pessoa.
- 11 testes novos de geometria; navegador com busca real, estados, persistência
  e exportação. Recursos da v0.11 preservados, sem alteração no esquema do banco.

## 0.11.0 — 26/11/2026

- Áreas de exclusão persistidas por página, com desenho/redesenho no visualizador,
  prévia obrigatória do impacto e controle de versão. Ao aplicar, pontos existentes
  na área são excluídos com auditoria, inclusive manuais/confirmados. Busca por
  amostra, biblioteca, nomenclatura, CAD e marcação manual respeitam as áreas.
- Prévia CAD obrigatória antes de confirmar. Visibilidade consultada no original,
  incluindo layers congelados/desligados e conjuntos invisíveis. Pontos inválidos
  já confirmados podem ser reabertos após revisão explícita. Mudanças no banco,
  nas áreas ou no original impedem aplicar uma prévia antiga.
- Projetos podem ser renomeados, arquivados e restaurados. Arquivados são
  protegidos contra edição. Plantas podem ser renomeadas, removidas dos totais e
  restauradas; originais, marcações, amostras e histórico permanecem guardados.
- Pasta de dados fixa por usuário, com importação inicial da pasta antiga.
  `--data-dir` e `BAUEN_DATA_DIR` permitem configuração explícita.
- Backup completo consistente em ZIP, com snapshot SQLite, arquivos e manifesto
  de integridade. Restauração/importação exige destino vazio, prévia válida e
  verificação de arquivos/caminhos/hashes. Não há mesclagem de bases.
- Migração aditiva do banco com cópia anterior preservada. Lançador Windows
  passa argumentos para `run.py`, que informa o caminho efetivo dos dados.
- Regra W desativada por padrão para evitar notas de potência. Ativação/desativação
  direta por projeto na configuração de nomenclaturas. Regras explícitas antigas
  são preservadas.
- Exportações somam somente plantas ativas, informam plantas removidas e áreas
  de exclusão. Versão continua centralizada em `bauen.__version__`.
- Cobertura de integração para totais, restauração, migração, bloqueio de edições
  durante backup, importação interrompida, corrupção e prévias obsoletas.
- Interface de gestão verificada com servidores Flask/Waitress reais.


## 0.10.2 — 26/11/2026

- Corrigida a promoção de monocromáticos por concordância vetor/imagem.
  Amostra sem evidência de cor também exige revisão. Evidência manual obrigatória
  tem precedência sobre os scores de imagem.
- Novos candidatos registram `sample_chromatic` e `review_reason` nos atributos;
  não há migração de banco nem mudança de estados antigos.
- Renderização considera a área visível, preserva pendentes/selecionados sem
  limite de 1.500 e informa quando outros marcadores são reduzidos por densidade.
- Centralizado o versionamento em `bauen.__version__`; HTML renderizado pelo
  servidor em `bauen/templates/index.html`; versão correta no JSON e no Excel.
- Reativado o teste de nomenclatura, auditoria e idempotência que usava versão
  fixa. O lançador de testes executa toda a suíte Python.
- Adicionados testes de preto/cinza até a exportação, limites de confirmação,
  páginas densas e avaliação de precisão por correspondência um a um.
- Criada bancada offline com gabarito explícito por SHA-256, página e categoria;
  métricas de candidatos separadas das métricas de confirmados. A CLI recusa
  sobrescrever gabaritos e relatórios existentes.
- Corrigidas descrições de busca acumulativa e confirmação na documentação.

## Próximas etapas

- **Validação em campo:** gabaritos humanos completos de outras pranchas,
  separados dos casos usados para ajustar o motor.
- **Entregue na v0.13:** módulos de interface, tarefas com progresso e pacote opcional de pranchas.
- **Expansão:** multiplicador de pavimentos priorizado para antecipação, metragem
  de infraestrutura e integração futura com o Orçamentos.

A v0.12 verifica contexto geométrico local; interpretação semântica e treino de
IA continuam fora desta entrega. As etapas acima seguem pendentes.


## Guias históricos até a v0.10.1

Registro histórico. Para instalação e uso atuais, consulte README.md.

### LEIA_PRIMEIRO_v0.10.0

BAUEN QUANTITATIVOS v0.10.0 — interface minimalista

O QUE MUDOU
- A planta ocupa a maior parte da tela. Projetos e arquivos ficam em um
  painel temporário, aberto pelo nome do projeto ou pela grade da barra azul.
- Barra principal curta: navegar, Marcar, selecionar, Buscar iguais,
  Ferramentas, desfazer, refazer e modo foco.
- Ferramentas reúne biblioteca de símbolos, validação de textos, troca e
  cadastro de equipamento, exclusão de pontos, acervo, referências,
  piloto de aprendizado e informações do arquivo.
- Ações / Ctrl+K abre uma busca por comandos. Digite o nome, navegue com
  as setas e pressione Enter. Esc fecha sem sair do modo foco.
- Exportar reúne Excel e JSON. O ícone de ajustes no canto superior direito
  reúne tema claro/escuro, tamanho de texto, exibição das marcações e ajuda.
- As opções de marcação aparecem somente ao marcar. As ações em lote
  aparecem quando há ocorrências selecionadas.
- O zoom fica sobre a planta. Quantidades, pendências e ocorrências
  continuam à direita. Em telas estreitas, o painel começa recolhido.
- Buscar iguais permite escolher o equipamento na própria janela.
  Sensibilidade e limite à área visível ficam em Ajustar a busca.

ATALHOS
Ctrl+K: buscar ações; Ctrl+S: confirmar salvamento;
Ctrl+Z: desfazer; Ctrl+Y: refazer.
V: navegar; C: marcar; S: selecionar. Roda do mouse: zoom.
Os atalhos de ferramenta não interferem na digitação dos campos.
Desfazer/refazer continua limitado à sessão e ao arquivo atual.

ATUALIZAR E PRESERVAR PROJETOS
1. Feche o servidor da versão anterior e faça backup da pasta data.
2. Extraia este ZIP em uma pasta nova.
3. Copie a pasta data COMPLETA anterior para a pasta nova, ao lado de
   run.py, antes de iniciar. Não copie a pasta .venv.
4. Use Python 3.12 de 64 bits. Execute INSTALAR.bat na pasta nova e
   depois INICIAR_BAUEN_QUANTITATIVOS.bat.
5. No navegador, use Ctrl+F5. Confira v0.10.0 no menu de ajustes.

VALIDAÇÃO
Fluxos testados em navegador Chromium com servidor Flask e banco temporário:
menus, Ctrl+K, marcação, Ctrl+Z/Y/S, correção em lote, persistência,
exportações Excel/JSON e comportamento responsivo.
Os arquivos .bat foram mantidos com finais de linha Windows; a execução
nativa do instalador no Windows não foi testada neste ambiente.
Esta atualização reorganiza a interface. Não modifica o motor de detecção.

### LEIA_PRIMEIRO_v0.10.1

BAUEN QUANTITATIVOS v0.10.1 — barra lateral contextual e ajustável

O QUE MUDOU
- As seis ações existentes aparecem em um único painel contextual abaixo da
  ocorrência selecionada. O painel reserva espaço para não cobrir outros itens.
- Ao selecionar mais ocorrências, o painel acompanha o último item selecionado
  visível e informa o total. As ações continuam valendo para toda a seleção.
- Selecionar todas mantém o painel junto ao primeiro item, evitando um salto
  até o fim da lista. A seleção inclui os itens ainda não carregados na tela.
- Sem seleção, o painel desaparece. A caixa Selecionar todas continua disponível.
- Se uma ação fizer os itens saírem do filtro atual, as ações permanecem ao final
  da lista para permitir Reabrir, Observação ou Limpar seleção.
- Seleções na planta abrem a aba Ocorrências; no modo foco o painel continua
  oculto até sair desse modo. Itens selecionados além dos 200 iniciais são carregados.
- Arraste a borda esquerda da barra direita para ajustar sua largura. O intervalo
  normal é de 260 a 600 pixels, limitado também pelo espaço disponível na tela.
  A planta mantém o centro e o nível de zoom durante o arraste.
- A largura fica salva neste navegador e é recuperada ao reabrir o aplicativo.
  Trocar a aba, recolher o painel ou mudar de projeto não perde a preferência.
- Pelo teclado: foque a borda com Tab; seta esquerda amplia, direita reduz,
  Shift acelera, Home usa o mínimo e End o máximo. Esc cancela um arraste.
- Campos, textos e botões se adaptam à largura. Temas, cores e ações preservados.

ATUALIZAR E PRESERVAR PROJETOS
1. Feche o servidor anterior e faça backup da pasta data.
2. Extraia este ZIP em uma pasta nova.
3. Copie a pasta data COMPLETA anterior para a nova pasta, ao lado de run.py,
   antes de iniciar. Não copie a pasta .venv.
4. Use Python 3.12 de 64 bits. Execute INSTALAR.bat e, depois,
   INICIAR_BAUEN_QUANTITATIVOS.bat.
5. No navegador, use Ctrl+F5. Confira v0.10.1 no menu de ajustes.

VALIDAÇÃO DESTA ATUALIZAÇÃO
- Testes em Chromium com API simulada e 205 ocorrências: seis ações, cargas
  de atualização com versões, seleção única/múltipla/todas, confirmação cancelada,
  filtros, troca de página, seleção fora dos 200 itens iniciais e foco do teclado.
- Arraste, limites, teclado, cancelamento com Esc, recarga, recolher/expandir,
  modo foco e preservação do enquadramento durante o redimensionamento.
- Larguras de tela 375, 650, 900, 1100 e 1440 pixels, limites mínimo/máximo,
  texto normal/ampliado e temas claro/escuro; sem transbordamento horizontal
  nos elementos verificados. Inspeção visual das capturas.
- Teste existente de viewport: respostas atrasadas, alinhamento, descarte de
  imagens, requisição única e alternativa DXF aprovado; sintaxe JavaScript válida.
- Motor de detecção, banco de dados e funções de atualização em lote mantidos.
  O instalador Windows e a suíte completa do servidor não foram executados.

REPETIR OS TESTES DE INTERFACE (DESENVOLVIMENTO)
Com Node.js e Playwright instalados:
  npm install --no-save playwright
  npx playwright install chromium
  node tests/test_review_ui.js
  node tests/test_viewport.js
O teste de interface cria um servidor temporário com dados fictícios.
Não lê nem modifica os projetos reais.

### LEIA_PRIMEIRO_v0.5.0

# BAUEN Quantitativos v0.5.0 — compatibilidade UBT e biblioteca de símbolos

## O que foi corrigido

- O detector vetorial não abandona a contagem quando uma página ultrapassa 90.000 caminhos gráficos. O primeiro detector exato mantém a proteção de memória; o segundo detector, com índice por tipo e tamanho de traço, funciona em páginas maiores.
- Símbolos desenhados em preto e cinza passam a ser candidatos. Antes eram inteiramente descartados por um filtro cromático.
- A comparação tolerante pesquisa elementos com pequenas diferenças de tamanho, geometria e tonalidade, preservando o teste cruzado de vários traços e o controle de duplicidades.
- Ocorrências monocromáticas e correspondências transferidas da biblioteca **ficam pendentes de revisão**. O sistema não os considera quantitativos confirmados automaticamente.
- Nova **Biblioteca de símbolos**: cada amostra ensinada pode ser guardada no projeto, vinculada ao equipamento. Você pode aplicar múltiplas amostras à página corrente de qualquer PDF do mesmo projeto. O catálogo permite mais de oito categorias; a interface aceita até 60 amostras por operação por desempenho (e mais modelos podem permanecer salvos).
- Uma nova busca preserva detecções, confirmações e rejeições anteriores; a migração do SQLite mantém os levantamentos já existentes.

## Como usar

1. Extraia o ZIP em uma **nova pasta** no Windows. Feche as versões antigas antes de abrir a nova.
2. Rode `INSTALAR.bat` e `INICIAR_BAUEN_QUANTITATIVOS.bat`.
3. Confira o cabeçalho **Local · v0.5.0**. Se o navegador mostrar outra versão, feche a janela e abra o endereço do novo terminal.
4. Crie um projeto (ex.: UBT) e importe suas plantas do mesmo projeto nele.
5. Escolha o equipamento ou crie outro com `+`. Clique em **Quantificar automaticamente**, delimite com cuidado um símbolo e mantenha marcada a opção **Guardar esta amostra na biblioteca do projeto**.
6. Para procurar vários tipos, clique em **Biblioteca de símbolos**, selecione os modelos guardados e aplique à página aberta. A ferramenta não tem limite de oito categorias diferentes.
7. Confira os pontos pendentes, exclua legendas/detalhes/falsos positivos, confirme só os equipamentos reais e depois exporte o Excel.
8. Se uma planta usa outro desenho para o mesmo equipamento, **ensine outra amostra dessa planta**. Não se trata de um classificador universal de símbolos desconhecidos.

## Verificação com arquivos reais do usuário (PDFs não incluídos no ZIP)

- `UBT-ELE-F101-TER-EPR-PE-R02.pdf`: rotação 270°, 119.097 caminhos vetoriais; seleção de símbolo circular cinza; 36 posições candidatas.
- `UBT-ELE-F108-PV1-EPR-PE-R01.pdf`: rotação 270°, 54.653 caminhos vetoriais; seleção de símbolo retangular cinza; 40 posições candidatas.
- Esses números são **correspondências gráficas de um símbolo cada**, não quantitativos finais nem contagem de todas as disciplinas da prancha.
- Testes automatizados: reconhecimento da versão anterior (incluindo Lorena), 12 tipos de símbolos no mesmo PDF, repetição em outra página/PDF com geometria equivalente, migração da base mantendo dados existentes.
- A interface/API Flask não foi executada integralmente neste ambiente devido à indisponibilidade dos pacotes Flask/Waitress. Python compila e JavaScript passou na análise de sintaxe. Faça uma validação no Windows com instalação das dependências antes de usar em produção.

## Limitações importantes

- O modelo da biblioteca é uma **amostra geométrica**, não uma IA treinada que entende qualquer simbologia de qualquer projetista.
- Exemplos de outra prancha com desenho diferente podem retornar zero candidatos; treine uma segunda variante desse símbolo. Aumentar sensibilidade indiscriminadamente pode introduzir falsos positivos.
- Projetos muito grandes podem precisar de tempo de processamento e memória. Recomenda-se testar poucas amostras por vez nas primeiras verificações.
- A versão não identifica semanticamente qual objeto gráfico é câmera, detector etc. Você escolhe a categoria da amostra e depois revisa os candidatos.
- Não conta comprimentos, cabos, eletrodutos nem substitui validação técnica.

## Proteção de dados

Faça cópia da pasta `data` com o sistema fechado. Para migrar um levantamento antigo, copie a pasta `data` da versão anterior para a nova **antes da primeira execução**, com ambas as versões fechadas. O banco de dados da versão antiga permanece com você.

### LEIA_PRIMEIRO_v0.6.0

# BAUEN Quantitativos v0.6.0 — Leia primeiro

## Instalar

1. Feche a versão anterior e guarde **uma cópia completa da pasta `data`**.
2. Extraia o ZIP em uma pasta nova e copie a pasta `data` somente se quiser recuperar seus projetos antigos.
3. Instale Python 3.12 (64 bits), caso ainda não tenha. Execute `INSTALAR.bat`, depois `INICIAR_BAUEN_QUANTITATIVOS.bat`.
4. Acesse `http://127.0.0.1:8765`; o cabeçalho deve mostrar `v0.6.0`.
5. Se desejar, execute `TESTAR_MOTOR.bat` para verificar o motor com exemplos reproduzíveis.

## O que foi corrigido

Agora o sistema compara o **PDF vetorial e a imagem** ao mesmo tempo, incluindo em uma folha que mistura símbolos CAD e símbolos rasterizados. Bibliotecas reutilizam modelos de outras páginas por comparação visual ou vetorial. Uma amostra com apenas uma ocorrência pode ser salva para utilização futura.

As marcações certas ou erradas já revisadas devem ser preservadas na pasta `data`, que não é alterada pela extração do ZIP. Símbolos em preto/cinza ou com correspondências incertas continuam **pendentes** para conferência.

## O que não foi prometido

Não existe ainda reconhecimento universal de símbolos desconhecidos, nem um modelo de IA supervisionado comprovadamente treinado para todos os fabricantes/projetistas. A validação da interface completa em Windows ainda depende da execução no seu computador. Leia o relatório de testes antes de considerar qualquer quantitativo definitivo.

### LEIA_PRIMEIRO_v0.6.1

# BAUEN Quantitativos v0.6.1 — Banco inicial de referências

**Mudanças reais:**
- 32 amostras visuais extraídas de legendas de projeto RAM-HSBC1 (detecção, segurança e telecom).
- Novas categorias cadastradas automaticamente quando o sistema iniciar, preservando as já cadastradas, inclusive alterações feitas pelo usuário.
- Botão **Referências (32)** no visualizador para navegar nas imagens e descrições.
- Inventário técnico de 12 PDFs e análise separada dos códigos elétricos L01–L08.
- Teste de migração do banco e integridade da biblioteca.

**Não foi implementado:** treinamento neural automático, detecção baseada diretamente nos thumbnails da legenda, extração nativa do DWG, precisão comprovada nos 12 desenhos. Os símbolos de legenda não podem ser contabilizados como equipamentos de planta.

A v0.6.1 não altera o motor híbrido nem as contagens existentes; esta é uma atualização de biblioteca e preparação de exemplos rotulados para futura validação.

Para executar: feche a versão antiga, preserve backup da pasta `data`, extraia em pasta nova, execute `INSTALAR.bat` e `INICIAR_BAUEN_QUANTITATIVOS.bat`. O catálogo novo aparece na seleção de disciplina/equipamento. Clique **Referências (32)** para visualizar exemplos.

DWG 1298-AP-EL-410-SD-TP1B-R00.dwg: arquivo identificado como AutoCAD 2018–2020. Exige conversão externa para DXF para leitura estrutural pelo aplicativo atual.

### LEIA_PRIMEIRO_v0.7.0

# BAUEN Quantitativos — v0.7.0 (Reformulação visual)

A v0.7.0 muda a interface; o motor, a API e as rotinas de banco de dados da v0.6.1 **não foram alterados**.

## Mudanças

- Cabeçalho compacto e identidade visual azul sólido da BAUEN.
- Modos claro e escuro com cores mais legíveis; o escuro usa fundo preto/grafite, mantendo azul nos controles de destaque.
- Menu lateral redimensionável, com recolhimento por botão e preferência persistida no navegador.
- Barra de ações dividida em comandos de reconhecimento e ferramentas da planta; menos poluição visual.
- Modo foco para aumentar a planta temporariamente e ocultar o painel inferior de resultados, sem excluir dados.
- Resultados organizados, com tabela que pode ser recolhida, filtros e ações preservadas.
- Ajuste de fonte sem redimensionar o zoom de todo o navegador.
- Biblioteca de 32 referências redesenhada para seguir o mesmo estilo visual.
- Melhoria no espaço de navegação em telas menores e mensagens de ajuda mais curtas.

## Instalar no Windows

1. Feche a versão anterior e copie toda a pasta **data** para um local seguro (não apenas o arquivo SQLite).
2. Extraia este ZIP em uma **pasta nova**. Não o instale por cima da versão antiga.
3. Para restaurar os levantamentos, copie a pasta **data** anterior para a nova pasta **antes de abrir o programa**.
4. Execute `INSTALAR.bat` e depois `INICIAR_BAUEN_QUANTITATIVOS.bat`.
5. No navegador, abra `http://127.0.0.1:8765` e confirme `v0.7.0` no cabeçalho.

Se você tiver o sistema antigo em cache, pressione Ctrl+F5 com a nova versão aberta. O programa usa Python 3.12 e instala bibliotecas de `requirements.txt` (primeira instalação requer acesso para baixá-las).

## Atalhos e controles

- **Painel lateral:** ícone ao lado da marca BAUEN; a largura também é ajustada arrastando a borda. Ambas as preferências ficam salvas localmente.
- **Modo foco:** botão na barra de ferramentas; clique de novo para sair. Escape também sai do foco.
- **Recolher resultados:** seta no canto direito do cabeçalho da tabela.
- **Tema:** ícone de sol/lua no topo.
- **Fonte:** botão `Aa` no topo.
- **Planta:** V = navegar; S = selecionar; C = correção manual. Roda do mouse = zoom; botão Enquadrar restaura o enquadramento.

## Escopo e validação

Testados o parser dos arquivos de interface, a sintaxe JavaScript, os testes automatizados disponíveis de biblioteca/vetores/motor híbrido. Os identificadores dos controles existentes foram preservados. **Não foi possível concluir inspeção visual nem teste de uso do navegador nesta infraestrutura**, que bloqueou a abertura de páginas no Chromium, e não há Flask/Waitress disponíveis neste ambiente. Confira instalação e interação local no Windows antes de substituir o aplicativo em operação.

A v0.7.0 **não** torna o reconhecimento mais preciso, não treina uma rede neural e não altera a contagem, o banco, a exportação, o piloto de IA ou os arquivos PDF/DXF. Para esses itens, valem os avisos da v0.6.1.

### LEIA_PRIMEIRO_v0.7.1

# BAUEN Quantitativos v0.7.1 — acervo técnico de pranchas

Esta atualização incorpora **17 PDFs** fornecidos para complementar as referências utilizadas no levantamento assistido. Mantém o reconhecimento híbrido existente (vetor + imagem) da v0.6.1 e a interface da v0.7.0.

## O que foi acrescentado

- Acervo integrado com 17 folhas PDF originais, distribuídas em cinco conjuntos: NCN007 (4), GAB (3), RAM-HSBC1 (6), REB (2) e 1181 (2).
- Identificação de arquivo, projeto, revisão informada no nome, disciplina geral, prévia, número de páginas, caminhos vetoriais e soma SHA-256.
- Botão **Pranchas (17)** na barra de ações. Com um projeto ativo, abra o acervo e clique **Importar** na folha desejada. Ela será copiada para `data/files` e aparecerá como PDF comum, disponível para seleção de símbolo e revisão.
- Verificação de integridade SHA-256 na importação; impedimento de duplicidade da mesma folha no mesmo projeto; rastreabilidade da origem nos metadados.
- Testes automatizados para existência e integridade das 17 referências e para a API de importação.

## O que NÃO foi feito automaticamente

- Não houve treinamento de rede neural nem ajuste empírico dos limiares de detecção.
- Não foram inferidos gabaritos de equipamentos, símbolos positivos/negativos ou quantidades certas a partir das plantas, legendas ou diagramas.
- As 17 folhas não são amostras rotuladas para o **Piloto IA**. A confirmação humana e a exclusão das legendas continuam obrigatórias.
- Plantas de pavimento, detalhes e diagramas devem ser tratados separadamente. Não conte uma legenda ou detalhe repetido como instalação executada.

## Conferência antes do levantamento

1. Selecione o projeto correto e importe apenas pranchas pertencentes a ele. Folhas de cinco empreendimentos diferentes estão juntas na biblioteca para consulta, mas não representam um único quantitativo.
2. Confirme se a revisão do nome do arquivo é a revisão aprovada para a obra. As folhas foram preservadas como recebidas.
3. Escolha disciplina/equipamento e selecione uma amostra real *na área de planta*, evitando legenda, quadro e nota.
4. Revise todos os candidatos pendentes, falhas de reconhecimento e possíveis duplicidades. O Excel final separa confirmados e pendentes.
5. Para melhorar efetivamente a precisão da IA, registre exemplos positivos e falsos positivos revisados no **Piloto IA** e forneça um gabarito de conferência por prancha/categoria.

## Instalação e proteção dos dados

Instale em uma **pasta nova**, com Python 3.12, executando `INSTALAR.bat` e `INICIAR_BAUEN_QUANTITATIVOS.bat`. Antes de abrir, **copie toda a pasta `data` da instalação anterior para um backup**, com o programa fechado. Para conservar os levantamentos, leve a pasta `data` anterior ao novo diretório **antes** da primeira execução. Não mescle bancos diferentes sem backup.

O acervo fica em `biblioteca_pranchas/`; a lista de referências está em `manifesto.json` e `catalogo.csv`. Um script auxiliar em `scripts/montar_acervo_pranchas.py` permite reconstruir o acervo de uma pasta de PDFs com o mesmo esquema de nomes.

## Limites da validação

Os PDFs foram abertos em Linux com PyMuPDF, com inspeção de página, palavras e caminhos vetoriais, e as prévias foram produzidas. O mecanismo de contagem não foi certificado para nenhuma das 17 folhas. Execute `TESTAR_MOTOR.bat` e confira o uso no Windows antes de adotar esta versão em produção.

### LEIA_PRIMEIRO_v0.7.2

# BAUEN Quantitativos v0.7.2 — validação por nomenclatura

Esta versão acrescenta uma **segunda etapa opcional** ao reconhecimento híbrido
por símbolos da v0.7.1. Não existe aprendizado neural automático nem contagem
certificada pelas plantas recebidas.

## Novidade principal

1. Use **Quantificar automaticamente** ou **Meus símbolos** para reconhecer os
   equipamentos com as amostras vetoriais/visuais existentes.
2. Na planta PDF aberta, clique **Validar nomenclaturas**.
3. Confira o perfil de códigos do projeto: `TM#` significa código TM mais um
   número de 1 a 8 (ex.: TM1, TM2); `W` aponta o ponto wireless do projeto
   RAM-HSBC1. **AP não é uma regra global**: cadastre `AP` na categoria correta
   somente após verificar a legenda do seu projeto.
4. Defina a região e a cor dos códigos e clique **Analisar · prévia**. A prévia
   **não altera nenhuma marcação**. Tesseract OCR, se disponível, lê letras CAD
   desenhadas como vetores; palavras nativas também são examinadas.
5. Revise a prévia e clique **Vincular e criar pendências** para adicionar as
   evidências textuais ao projeto. O sistema distingue:
   - **Símbolo + texto compatíveis:** uma única marcação com duas evidências;
   - **Apenas texto:** uma ocorrência **pendente**, aguardando inspeção;
   - **Conflito:** marcação colocada **pendente** para revisão, sem trocar a
     categoria anteriormente determinada pelo símbolo;
   - **Ambíguo:** resultado exibido para inspeção, sem criar contagem duplicada;
   - **Já cadastrada:** preserva marcação anterior, inclusive rejeições.
6. Na tabela, abra **Localizar** para conferir a posição. Confirme ou exclua as
   pendências antes de exportar o quantitativo.

O detector por símbolos é o mesmo da v0.7.1 e **não é executado novamente**
pela validação textual. Inversamente, se encontrar um símbolo depois de uma
marcação por texto, a associação tenta aproveitar a mesma posição em vez de
criar outra marcação. Este fluxo é voluntário por prancha/página.

## Posições versus RJ-45

A legenda das pranchas TEL define `TMX` como **X = número de pontos RJ-45**.
Assim, `TM2` pode representar **1 posição física, 2 pontos RJ-45**, não dois
dispositivos físicos. As evidências por código ficam nos atributos e o Excel
ganha a aba **Pontos RJ45** quando houver dados textuais. Nela, pontos
confirmados e pendentes aparecem separadamente. Uma marcação só entra no
quantitativo final depois de confirmada.

A posição textual `TM#` entra na categoria genérica de telecomunicação quando
nenhum símbolo indica tipo/altura da instalação. Caso um símbolo compatível
seja reconhecido, a categoria específica do símbolo é preservada ou adotada.
Não se infere altura de montagem apenas de `TM2`.

## Recorte e desempenho do OCR

Por padrão, a segunda etapa examina **80% à esquerda e 92% superiores da
prancha**, para não contabilizar a legenda e o carimbo comuns nas folhas
RAM-HSBC1. Esse recorte não é universal: se houver equipamentos na área
excluída, ajuste o zoom do visualizador e marque **Usar exatamente a região
visível**. Confira também se a região escolhida contém apenas a planta.

O OCR adicional usa [Tesseract OCR](https://github.com/tesseract-ocr/tesseract).
Ele deve estar instalado separadamente e acessível pelo comando `tesseract`
no PATH do Windows. **Não é obrigatório para iniciar o BAUEN**; sem ele,
funciona a leitura de texto nativo, mas os códigos desenhados por traços
geométricos podem não ser encontrados. O programa sinaliza essa situação.
O OCR renderiza recortes em alta resolução do PDF original e permite selecionar
letras magenta/roxo ou preto/cinza.

Um resultado OCR é apenas uma hipótese, mesmo com confiança aparente alta;
alguns códigos se sobrepõem ou ficam rotacionados. Não reclassifique `TM23`
como `TM2` ou `TM3` sem revisão. A busca de texto não garante que todas as
instalações foram localizadas.

## Configurações futuras

Em **Validar nomenclaturas > Configurar nomenclaturas deste projeto**, cadastre
códigos exatos (`AP`, `W`, `CAM`) ou prefixos numéricos (`TM#`), vincule-os à
categoria do catálogo, informe a família e a quantidade fixa de RJ-45 ou
extração pelo sufixo. Regras ficam restritas ao projeto. Para outra disciplina
ou padrão de legenda, configure as associações antes da análise.

## Atualização e dados anteriores

1. Feche a versão antiga e **faça backup integral de `data/`** (banco e PDFs).
2. Extraia esta versão em **pasta nova**; não substitua arquivos da versão antiga.
3. Copie `data/` antigo para a nova pasta antes de abrir o aplicativo, caso
   queira manter seus projetos. A atualização cria automaticamente a tabela de
   nomenclaturas, sem apagar marcações, auditoria ou modelos anteriores.
4. Continue a usar **INSTALAR.bat** e o lançador habitual no Windows. Tesseract
   é opcional e tem instalador separado.
5. Execute **TESTAR_MOTOR.bat** e valide manualmente a amostra da sua própria
   planta antes de adotar resultados em produção.

## Material adicional e testes

O acervo agora contém **20 PDFs**, incluindo as três pranchas de
telecomunicações `RAM-HSBC1-TEL-A-104/105/106`. Os nomes com sufixo de
download `(1)` foram normalizados na pasta de referências; os bytes originais
são preservados e verificados pelo SHA-256.

A análise de bancada nas três folhas TEL recuperou vários `TM1`, `TM2` e `W`
mediante texto nativo + OCR seletivo. Esses números são apenas **candidatos
parciais**, não um gabarito certificado de contagem. A suíte de testes cobre
regressões do reconhecimento híbrido, associação espacial, conflitos, regras
por projeto, exclusão de legenda, exportação, deduplicação e persistência.

### LEIA_PRIMEIRO_v0.8.0

BAUEN QUANTITATIVOS 0.8.0 — ICDA E MOTOR GRÁFICO

COMO ABRIR
1. Extraia o ZIP inteiro. Não execute de dentro do arquivo compactado.
2. Abra INICIAR_BAUEN_QUANTITATIVOS.bat.
3. A primeira instalação precisa de Python 3.12 de 64 bits e internet para baixar as dependências.
4. O sistema abre em http://127.0.0.1:8765. Mantenha o terminal aberto.

SUAS 12 NOVAS PRANCHAS
Crie ou escolha o projeto, clique em Pranchas (32), localize ICDA 26-012 e clique em Importar conjunto.
As 12 folhas estão incluídas com seus PDFs originais, prévias e revisão R01.
As 20 pranchas anteriores foram mantidas. Arquivos já importados no projeto não são duplicados.
Os símbolos de cada equipamento continuam sendo definidos por uma amostra na planta.
A importação não cria quantitativos aprovados e não multiplica automaticamente pavimentos tipo.

MOTOR GRÁFICO
- O zoom carrega a área visível diretamente do PDF em maior resolução.
- Mantém a prévia enquanto prepara o detalhe; respostas de uma página anterior são descartadas.
- Até 3 milhões de pixels por recorte, escala limitada a 12 pixels/ponto e cache de 8 recortes.
- Conserva o zoom ao atualizar resultados e agrupa a atualização das marcações por quadro de tela.

RECONHECIMENTO
- A comparação exata reutiliza a leitura dos vetores já realizada pela análise tolerante.
- Reconhece amostras com um único caminho composto (por exemplo, um círculo), antes descartadas pelo ramo exato.
- Compara também os traços internos para evitar confundir um círculo simples com outro que contenha um símbolo.
- Considera segmentos horizontais e verticais na assinatura exata.
- Separa traços coloridos de parte do contexto arquitetônico cinza quando a amostra contém geometria colorida suficiente.
- A validação tolerante não reutiliza um mesmo traço do destino para satisfazer vários traços da amostra.
- Correspondências com apenas um caminho continuam pendentes, mesmo com apoio do raster.

MANTER PROJETOS EXISTENTES
Feche a versão antiga. Faça uma cópia de segurança da pasta data inteira.
Copie a pasta data da versão antiga para dentro da pasta BAUEN_Quantitativos_v0.8.0 antes de iniciar.
Copie a pasta inteira, incluindo arquivos importados; não copie somente o banco SQLite.
O esquema do banco não mudou nesta atualização. Não abra duas versões usando a mesma pasta data.
Não é preciso copiar a pasta .venv; o instalador prepara o ambiente desta versão.

LIMITES IMPORTANTES
Estas pranchas contêm muito texto convertido em curvas. O filtro por nomenclatura só lê texto extraível; esta versão não acrescenta OCR nem decodificação das letras desenhadas.
Os PDFs ampliam o acervo de referência e os testes. Não representam treinamento de uma rede neural.
Revise legenda, detalhes repetidos, áreas de busca e diferenças entre os equipamentos antes de confirmar a contagem.
As 12 pranchas passaram por testes de importação e renderização. Não existe gabarito completo aprovado para medir precisão e cobertura do levantamento inteiro.
O código foi testado em Python 3.12/Linux. O instalador Windows foi preservado e revisado, mas não executado em um computador Windows nesta validação.
Veja docs/VALIDACAO_v0.8.0.md para os resultados e limites dos testes.

### LEIA_PRIMEIRO_v0.9.0

BAUEN QUANTITATIVOS — v0.9.0
Identidade BAUEN e levantamento manual

COMO ABRIR
Requisito: Python 3.12 de 64 bits (o instalador atual usa esta versão).
1. Extraia o ZIP inteiro em uma pasta do computador.
2. Execute INSTALAR.bat na primeira utilização desta pasta.
3. Execute INICIAR_BAUEN_QUANTITATIVOS.bat e mantenha o terminal aberto.

PARA MANTER OS PROJETOS DA VERSÃO ANTERIOR
Feche o sistema. Faça uma cópia de segurança da pasta data da versão antiga.
Copie a pasta data completa para dentro da nova pasta, ao lado de run.py,
antes de iniciar a nova versão. Não copie apenas o arquivo de banco de dados:
a pasta contém também as plantas e arquivos dos projetos.
O formato existente do banco é preservado; não há migração destrutiva.

MARCAÇÃO MANUAL
1. Crie/abra um projeto e importe sua planta.
2. Escolha a disciplina e o equipamento.
3. Clique em “Marcar manualmente” ou pressione C.
4. Clique em cada dispositivo na folha. Cada clique cria uma ocorrência.
   O padrão “Já conferido · contar no total” inclui os pontos no quantitativo.
   Se precisar revisar depois, escolha “Pendente · revisar depois”.
5. Arraste para navegar e use a roda do mouse para ampliar, mesmo no modo manual.
6. Ctrl+Z ou “Desfazer” exclui o último ponto manual desta página criado
   na sessão atual. A exclusão mantém o histórico.
7. “Excluir ponto” (E): clique em uma marcação para tirá-la da contagem.
   Na tabela, filtre “Excluídos” e use “Reabrir” ou “Confirmar” para restaurar.
8. Esc ou “Concluir” encerra a marcação. O salvamento é automático.

A seleção de equipamento também fica acima da planta durante a marcação,
inclusive quando o painel lateral está recolhido. Pontos fora da folha e
marcações repetidas do mesmo equipamento na mesma posição são recusados.
Cliques consecutivos são salvos em sequência; aguarde “Tudo salvo” antes
de fechar. Se aparecer erro de salvamento, confira o ponto e repita a ação.

ÁREA DA PLANTA
O tema escuro usa fundo grafite, painéis discretos e ações em azul conforme
a referência enviada. O símbolo BAUEN foi extraído da imagem de referência.
A tabela de resultados começa recolhida. A barra lateral pode ser recolhida
ou redimensionada. “Modo foco” oculta os painéis para ampliar a planta.
O botão de tema continua oferecendo modo claro.

CONTAGEM E EXPORTAÇÃO
Marcações manuais confirmadas entram no resumo, no Excel e no JSON.
Pendentes e excluídos continuam separados. A detecção automática, biblioteca
de símbolos, 32 pranchas e validação por nomenclatura foram preservadas.
Marcação manual não depende do reconhecimento automático.
DWG ainda precisa de conversão para DXF para permitir interação com a planta.

LIMITES
Desfazer cobre pontos manuais adicionados nesta sessão e nesta página.
Pontos antigos podem ser excluídos ou reabertos pela revisão.
O sistema continua local e não possui integração ativa com BAUEN Orçamentos.
A atualização não implica aumento na precisão do reconhecimento automático.

### LEIA_PRIMEIRO_v0.9.1

BAUEN QUANTITATIVOS — v0.9.1
Atalhos e painel lateral de quantitativos

ABRIR E PRESERVAR PROJETOS
1. Feche a versão antiga e faça uma cópia de segurança da pasta data.
2. Extraia este ZIP inteiro em uma nova pasta.
3. Copie a pasta data completa para a nova pasta, ao lado de run.py.
4. Execute INICIAR_BAUEN_QUANTITATIVOS.bat. Se necessário, o programa
   chama o instalador. Requisito mantido: Python 3.12 de 64 bits.

ATALHOS
Ctrl+Z: desfazer a última alteração de marcações na planta aberta.
Ctrl+Y: refazer a alteração desfeita.
Ctrl+Shift+Z: também refaz.
Ctrl+S: aguarda os pontos em gravação e confirma o salvamento do projeto.
Também há os botões Desfazer, Refazer e Salvar.

DESFAZER E REFAZER
Abrange adição manual de pontos, exclusão, confirmação, reabertura,
alteração de equipamento e observações, inclusive em seleções múltiplas.
Cada ação em lote é desfeita ou refeita como uma única operação.
As ações ficam separadas por planta durante a sessão. Se a última ação foi
em outra página da mesma planta, o sistema volta para essa página.
Ao executar uma nova alteração, a sequência de refazer dessa planta é limpa.
O histórico de desfazer/refazer reinicia ao recarregar ou fechar a página.
As marcações já salvas e o histórico de auditoria permanecem no banco.
Os atalhos não desfazem importação de arquivos, criação de projeto,
execução das buscas automáticas, configuração de regras ou de bibliotecas.
Ao editar um campo de texto, Ctrl+Z/Ctrl+Y continuam funcionando no texto.
Se houver formulário aberto, conclua ou feche o formulário antes de Ctrl+S.

SALVAMENTO
O salvamento automático continua ativo. Ctrl+S não baixa a página do navegador:
ele aguarda a fila de pontos, registra a confirmação no banco local e exibe
o horário do salvamento. Não gera cópia de segurança da pasta data.
Caso um ponto falhe ao salvar, confira a mensagem e a planta; Ctrl+S não
informa sucesso enquanto a sessão sinalizar essa falha.

QUANTIDADES NA LATERAL
O painel Quantitativos fica à direita do PDF, sem tabela abaixo da planta.
A aba Quantidades mostra os totais do projeto inteiro, incluindo todas as
plantas: confirmados e pendentes são separados.
A aba Ocorrências mostra as marcações da página atual, com seleção, filtros,
localização, classificação, confirmação, exclusão e observações.
Use a seta no cabeçalho para recolher/expandir o painel.
Em telas estreitas, ele abre como painel sobreposto na lateral direita.
Modo foco oculta os painéis para ampliar a planta.

COMPATIBILIDADE
Preserva a base e as funções da v0.9.0, incluindo marcação manual, busca
por símbolos, validação textual, biblioteca e exportações.
Não exige migração destrutiva do banco de dados.

### LEIA_PRIMEIRO_v0.9.2

BAUEN QUANTITATIVOS v0.9.2 — correção da barra lateral

ATUALIZAR
1. Feche a janela do servidor da versão anterior.
2. Faça uma cópia de segurança da pasta data.
3. Extraia este ZIP e copie a pasta data completa para a nova pasta,
   ao lado de run.py.
4. Execute INICIAR_BAUEN_QUANTITATIVOS.bat na nova pasta.
5. No navegador, pressione Ctrl+F5 e confira v0.9.2 no cabeçalho
   (o número fica oculto em janelas estreitas).
Requisito mantido: Python 3.12 de 64 bits.

BOTÕES DA BARRA AZUL, DE CIMA PARA BAIXO
- Grade: abre Projetos e arquivos. Sai do modo foco e revela o painel
  mesmo se ele estava recolhido. Clicar novamente não esconde o painel.
  Para recolher, use o botão de painel do cabeçalho.
- Mais (+): ativa a marcação manual e leva ao seletor de equipamentos
  acima da planta. Sem planta aberta, oferece criar projeto, importar
  arquivo ou escolher uma planta existente.
- Lista: abre o painel direito na aba Quantidades, mesmo se estava
  recolhido ou na aba Ocorrências. Sai do modo foco quando necessário.
- Documento: abre a Biblioteca de símbolos. Quando vazia, mostra
  Ensinar primeiro símbolo e acesso às 32 referências. Ensinar conduz
  à seleção de amostra na planta PDF. Com amostras existentes e PDF
  aberto, permite selecioná-las e aplicar à página atual.
- Interrogação: abre a ajuda.

Os nomes dos botões aparecem ao passar o mouse ou navegar pelo teclado.
O destino acionado recebe destaque. Em tela estreita, abrir Projetos ou
Marcação recolhe o painel direito para que ele não cubra a ferramenta.

PRESERVADO
Marcações manuais, Ctrl+Z/Ctrl+Y/Ctrl+S, quantitativos na lateral direita,
modo foco, temas, reconhecimento, acervo e exportações.
O histórico de desfazer/refazer continua limitado à sessão atual.

## 0.14.0 — motor detalhado (candidata)
- Busca raster adicional em resolução do PDF original para símbolos pequenos.
- Associação símbolo-texto com reserva de pares claros e revisão de conflitos.
- Consulte docs/VALIDACAO_v0.14.0.md antes de demonstrar.
