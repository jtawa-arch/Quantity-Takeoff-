# BAUEN Quantitativos — v0.19.0

**Novidade 0.19.0:** nesta fase o sistema trabalha só com **SDAI**. Catálogo,
quantitativo e exportação mostram apenas essa disciplina. Marcações de outras
disciplinas continuam guardadas no projeto, e a tela informa quantas são.
**Buscar iguais** ficou bem mais rápido e mostra os achados na planta enquanto
trabalha. Tudo o que ele encontra entra como **pendente**, com a semelhança em %.
Plantas, quantidades e exportação ficam separadas por **pavimento**.
Cada ação tem um lugar só na tela: veja [Onde estão os recursos](#onde-estão-os-recursos).

**Novidade 0.18.0:** visual claro, com as quantidades em tabela por disciplina e o
total do projeto sempre visível. O projeto é escolhido no cabeçalho. O menu
**Ajustes** (tamanho do texto e backup) abre pelo botão **BQ**, no canto superior
direito. O tema escuro foi retirado.

**Novidade 0.17.6:** na barra lateral **Plantas**, role para percorrer os
arquivos ou use **Shift + roda do mouse** para abrir a planta anterior ou
seguinte. Nomes longos quebram dentro do cartão.

**Novidade 0.17.0:** abas de plantas abertas, posição e zoom por página durante a sessão, painéis recolhíveis e redimensionáveis no desktop, personalização de marcadores e apresentação em tela cheia. Motor 0.16 e instalador corrigido para Python da Store preservados. Leia `ATUALIZACAO_0.17.0.txt`.

**Novidade 0.15.0:** recuperação de códigos por moldes locais da própria planta, leitura OCR distribuída por região e orientação, e busca de detalhes em áreas maiores. Resultados de recuperação são pendentes. Veja `docs/VALIDACAO_v0.15.0.md`.

Reúne a bancada de medição prevista na 0.12 com as buscas em segundo plano,
progresso, cancelamento e organização da 0.13. A rotação vetorial e a leitura de
símbolo + texto das versões anteriores permanecem disponíveis.

## Precisão: ajustar e medir a busca

Abra **Ferramentas → Precisão** ou procure “precisão” em **Ctrl+K**. No topo ficam os
dois ajustes do projeto: a **sensibilidade** da busca e o **limiar** para confirmar sem
revisão. Abaixo, **Medir com um gabarito** compara a busca com plantas conferidas:

1. **Projeto de referência:** importe duas ou três plantas e confira manualmente
   as posições de cada equipamento em cada página. Inclua os itens que o motor
   deixou passar e exclua as legendas. Termine todas as pendências do escopo.
2. Clique **Guardar gabarito conferido**, informe revisor e páginas/equipamentos
   conferidos por inteiro. O sistema congela as posições e identifica o original
   pelo SHA-256. Escopo com zero dispositivos é aceito mediante declaração.
3. **Projeto de teste separado:** importe os mesmos PDFs, selecione o mesmo código
   de equipamento e execute a busca. Para telecom, mantenha a categoria do gabarito
   compatível com a saída da busca TM. Avalie antes de corrigir ou descartar pontos.
4. Em **Medir com um gabarito → Avaliar projeto atual**, escolha o gabarito, origem dos
   candidatos e tolerância em pontos PDF. Marque se é resultado bruto ou revisado.
   A medição roda em segundo plano, respeitando o cancelamento da 0.13.
5. Confira acertos, falsos positivos, omissões, precisão, recall e F1. **Inspecionar
   falsos positivos e omissões** leva à posição na planta com um guia visual, sem
   criar marcações. Baixe o Excel ou o JSON reproduzível.

O gabarito não muda ao editar o projeto. Uma avaliação guarda suas próprias
previsões; correções posteriores não reescrevem o relatório. Importar um gabarito
JSON permite reutilizá-lo em outra instalação. O backup inclui gabaritos e testes.

Uma página não pode avaliar a si mesma a partir das mesmas posições do gabarito.
Detecções já alteradas ou descartadas só podem ser avaliadas como resultado
revisado. Compare versões com o mesmo gabarito, tolerância, origens e etapa de
revisão. As taxas descrevem apenas as páginas e categorias anotadas.

**Situação da referência humana:** o usuário informou que indicará um levantamento
conferido. Ele ainda precisa ser identificado e incorporado para medir precisão
em projetos reais. Os testes sintéticos desta entrega verificam o funcionamento
matemático e o fluxo; não comprovam precisão no acervo inteiro.
Veja [a consolidação dos objetivos](docs/CONSOLIDACAO_0.12_0.13.md).

## O que muda no uso diário

- Inicie a busca por amostra, biblioteca ou símbolo + texto e acompanhe o painel
  abaixo da planta. Os símbolos já encontrados aparecem na planta enquanto a busca
  continua. Você pode ampliar, mover e trocar a planta durante a análise.
- O painel mostra as etapas reais concluídas. O percentual é uma referência de
  etapas, não uma previsão de tempo restante. OCR mostra regiões e recortes lidos.
- Cancelar interrompe na próxima etapa segura; a operação atual pode levar algum
  tempo para responder. Nenhum resultado é gravado até o cálculo terminar.
- Você pode marcar, confirmar e excluir durante a busca de símbolos: no fim, os
  achados são conciliados com o que mudou. Nas leituras de texto e na medição de
  precisão, uma edição no meio descarta o cálculo, e a tela avisa. Suas edições
  ficam salvas nos dois casos.
- Recarregar a aba recupera o acompanhamento, sem reenviar a busca. Para símbolo +
  texto, use **Ver resultado** na planta e página de origem. Nos outros tipos, as
  ocorrências aplicadas estão na planta de origem. Reiniciar o servidor perde
  tarefas/prévias em memória, mas mantém o que já foi salvo no banco.

## Acervo opcional de 32 pranchas

O aplicativo principal não inclui os 32 PDFs de referência. Para usar esse acervo,
extraia **BAUEN_Acervo_32_Pranchas.zip dentro da pasta do aplicativo**, de modo que
`biblioteca_pranchas/manifesto.json` fique ao lado de `run.py`. Reinicie o aplicativo.
Você também pode copiar a pasta `biblioteca_pranchas` completa da versão antiga.
Com ele instalado, o botão **Importar do acervo** aparece no painel Projetos e arquivos.
Sem ele, o botão não aparece e você importa seus próprios PDFs/DXF/DWG normalmente.
As referências visuais de símbolos SDAI continuam incluídas.

## Como usar símbolo + texto

1. Abra o PDF e clique **Ferramentas → Símbolo + texto**. Deixe **O que fazer** em
   **Achar os símbolos de uma etiqueta**.
2. Informe a etiqueta (`TM#` lê TM1, TM2, TM3…) e o equipamento que ela representa.
   Essa associação fica salva no projeto. Escolha também a cor das etiquetas.
3. Analise a página inteira ou apenas a área visível. Áreas excluídas são respeitadas.
4. Confira a tabela: cada código tem posições e associação ao símbolo.
   O filtro de código mostra apenas TM1, TM2 ou TM3 na planta; a opção de contornos
   sem código ajuda a inspecionar lacunas. Esses filtros são apenas visuais.
5. Inspecione os códigos na planta e volte à prévia. Guarde os resultados pendentes.
   Os encontrados só por texto podem ser incluídos ou omitidos.
6. Confira e confirme os pontos corretos. A categoria é genérica quando não há
   evidência suficiente para determinar montagem/altura.

A prévia não grava marcas. Não há confirmação automática por OCR. Códigos com
associação ambígua ficam fora da gravação; contornos sem código legível são
informados como lacunas a revisar. A busca reaproveita ocorrências existentes e
preserva descartes e equipamentos incompatíveis já revisados.

Cada leitura trata uma etiqueta por vez, com o equipamento que você escolheu. A
associação geométrica usa contornos fechados compactos; símbolos distintos,
ilegíveis ou sem contorno compatível podem ficar identificados somente por texto.

O leitor novo é instalado pelo **INSTALAR.bat** junto às dependências. Não exige
instalação separada do Tesseract. Na primeira instalação é preciso internet;
os modelos vêm no pacote Python e os recortes são processados localmente.
Veja [a conferência deste arquivo](docs/CORRECAO_TM_v0.12.1.md).

Para comparar os pontos que já existem com as etiquetas escritas na planta, troque
**O que fazer** para **Conferir os pontos já marcados**. Essa opção usa todas as etiquetas
ativas do projeto; guarde, ative ou desative cada uma na mesma janela. Ela também mostra
uma prévia antes de gravar.

## Instalar e atualizar

1. Feche a versão antiga e preserve sua pasta `data` completa.
2. Extraia este ZIP em uma pasta nova. Não copie a `.venv` antiga.
3. Execute `INSTALAR.bat` e depois `INICIAR_BAUEN_QUANTITATIVOS.bat`.
4. Confira a versão no menu Ajustes, aberto pelo botão **BQ**. Os dados usam a mesma pasta fixa da v0.11:
   `%LOCALAPPDATA%\BAUEN\Quantitativos` no Windows.
5. Se já usa a v0.11 com a mesma configuração, seus projetos serão carregados.
   Para trazer dados de outra pasta, abra **Ajustes → Dados e backup →
   Trazer dados anteriores / restaurar backup**. Cole o caminho da pasta `data`
   antiga ou da pasta do aplicativo antigo. Confira a prévia e clique em Importar.
   A origem permanece intacta; os arquivos são copiados para a pasta fixa.

Se você já copiou a pasta `data` antiga inteira para dentro da pasta desta versão,
a primeira abertura a importa automaticamente quando a pasta fixa está vazia.
Se a pasta fixa já tem projetos ou equipamentos personalizados, nada é mesclado
ou substituído. O painel mostra o caminho efetivamente usado.

Nas próximas atualizações, a mesma pasta fixa será reutilizada. `--data-dir`
e a variável `BAUEN_DATA_DIR` continuam disponíveis para escolher outra pasta.
O lançador BAT aceita os argumentos de `run.py`.

O instalador continua usando **Python 3.12 de 64 bits**. Python 3.14 e a execução
dos BAT no Windows não foram validados nesta entrega. A primeira instalação
precisa de internet para obter as dependências; o levantamento roda localmente.
No Linux, a pasta padrão é `$XDG_DATA_HOME/bauen-quantitativos`, ou
`~/.local/share/bauen-quantitativos` quando essa variável não está definida.

## Levantamento automático

O sistema conta os equipamentos de SDAI sozinho e deixa para você só o que tem dúvida.

1. Clique em **Levantamento automático**, na barra da planta.
2. Escolha **onde levantar**: a planta aberta, um pavimento ou o projeto inteiro.
3. Confira a confiança mínima para **confirmar sem revisão**. Para mudar, use
   **Ferramentas → Precisão**; ela fica guardada no projeto.
4. Clique em **Iniciar levantamento**. Você pode continuar trabalhando. O painel abaixo
   da planta mostra as três etapas, e **Cancelar** encerra sem gravar nada.
5. No fim, abra **Ver resumo** e clique em **Revisar**.

| Etapa | O que faz |
|---|---|
| Contador | Lê a legenda da planta e encontra os símbolos. Usa também Meus símbolos, os blocos já classificados e as etiquetas |
| Inspetor | Confere cada achado e responde válido, suspeito ou rejeitado, sempre com o motivo |
| Aprovador | Confirma só o que é válido e alcança a confiança mínima. Suspeitos vão para revisão; rejeitados nunca são confirmados |

Áreas excluídas, legenda, notas e carimbo não contam. O Inspetor deixa para revisão:
etiqueta de outro equipamento, desenho parecido com outro, mais de uma central no
projeto, acionador sem avisador a até 5 metros e símbolo com tamanho ou cor diferente
do da legenda. O que repete ou cai em cima de um ponto que você já decidiu é rejeitado.

**Para conferir:** em Ocorrências, o filtro **Pendentes** traz primeiro os de menor
confiança, venham do levantamento, de Buscar iguais ou da marcação à mão. C confirma, Del exclui, e o próximo já fica selecionado. **Próxima planta**
leva à planta seguinte com algo pendente. O filtro **Excluídos** mostra também o que o
levantamento deixou de fora, e por quê; dá para reabrir.

**Para desfazer:** o resumo tem **Desfazer este levantamento**. Ele volta tudo ao que era
antes, com a opção de manter o que você já revisou. Os últimos 12 levantamentos ficam
no mesmo botão, em **Levantamentos anteriores**.

Suas decisões não mudam: pontos manuais e tudo o que você confirmou, excluiu ou alterou
ficam como estão quando o levantamento roda de novo. Ao confirmar símbolos que ele
deixou em dúvida só pelo tamanho ou pela cor, os próximos iguais passam sozinhos.

Limites:

- A legenda precisa ter texto e desenho vetorial. Legenda escaneada, ou com o texto
  convertido em traços, pode não ser lida. Nesse caso, ensine os símbolos com
  **Buscar iguais** e rode de novo.
- Sem legenda nem amostras, o sistema sugere com as **Referências**, que vieram de um
  único projeto. Tudo o que sai daí vai para revisão.
- No DXF, o equipamento vem do nome do bloco, dos atributos ou da legenda. O resumo
  lista os blocos que não deu para identificar.
- "Válido" não garante a contagem da obra. Confira o resumo antes de usar o número.

### IA do servidor BAUEN (opcional, sem custo)

O Inspetor e o Leitor de legenda usam a IA do servidor BAUEN **por padrão**, sem custo para
ninguém: as telas não mostram valores, e o servidor recusa qualquer modelo pago. Enquanto o
computador não estiver ativado, ou sem conexão, essas etapas são feitas por regras e o resumo
avisa. Não há chave de IA no computador nem login: o acesso é por ativação.

1. Peça ao administrador um código de ativação (12 letras e números, como `ABCD-EFGH-JKMN`).
2. No programa, abra **Ajustes (BQ) → IA e ativação**, digite o código e o nome do computador
   e clique em **Ativar**. O código vale uma vez. O acesso fica guardado no Gerenciador de
   Credenciais do Windows, nunca em arquivo, no banco ou no backup. A mesma janela mostra o uso
   do mês e permite remover a ativação.
3. Pronto: o próximo levantamento já usa a IA. Para fazer uma etapa só por regras, troque em
   **Levantamento automático → Agentes e limites**.

No Inspetor, cada recorte vai com um círculo verde em volta do ponto exato do achado, e a IA
julga só o que está dentro dele. Assim, um achado que caiu num fio ou numa parede, ao lado de
um símbolo de verdade, é rejeitado, em vez de ser confundido com o símbolo vizinho.

A IA não descarta sozinha um símbolo **idêntico** ao da legenda, de Meus símbolos ou ensinado
por você (desenho inteiro, 98% ou mais, sem traço a mais). Se a IA rápida o rejeitar, o modelo de
revisão, mais forte, olha de novo. Se ele também rejeitar, o ponto fica para você revisar, com o
motivo "Para a IA, não é este equipamento (…), mas o desenho é idêntico ao símbolo da legenda".
Nada que o Contador achou com certeza some sem você ver.

O Contador também manda para a IA os **quase iguais**: lugares onde o desenho do símbolo está
inteiro, mas há traço a mais em volta. Pode ser outro símbolo encostado (um avisador em cima de
um acionador) ou um símbolo diferente que contém o mesmo desenho. A IA olha e decide; sem IA, o
ponto fica para revisar, com o motivo "Desenho completo, com traços a mais em volta".

**Marcar à mão ensina o desenho.** Quando o projetista desenha um equipamento diferente da legenda
(o acionador PNE como círculo com ponto, e não com quadrado), o levantamento não o encontra. Marque
esse ponto à mão: o desenho em volta do clique é guardado em Meus símbolos ("aprendido da sua
marcação") e o próximo levantamento procura os iguais em todas as plantas do projeto. Aparece um
aviso só quando um desenho novo é guardado. Um clique em parede, num desenho já conhecido ou num
desenho guardado para outro equipamento não guarda nada. Excluir ou desfazer o ponto não apaga o
desenho aprendido (para tirá-lo, use Excluir amostra em Meus símbolos); trocar o equipamento do
ponto troca o da amostra.

O clique à mão encaixa no símbolo: caindo ao lado dele (até 15 pontos do desenho), o ponto vai para
o centro do símbolo mais perto. Um segundo ponto do mesmo equipamento no mesmo símbolo é recusado
("Este símbolo já tem um ponto de…"), então um clique errado não conta duas vezes. Longe de qualquer
símbolo, ou em planta escaneada, o ponto fica onde foi clicado.

O **Leitor de legenda** com IA ajuda quando a legenda chama um equipamento por outro nome
("DET. ÓPTICO ENDEREÇÁVEL", "SENSOR PONTUAL"): as regras continuam lendo a legenda, e a IA diz
qual equipamento do catálogo é cada linha que elas não reconheceram, uma vez por planta. Nada do
que ela propõe é usado antes da sua aprovação: no fim do levantamento, o painel mostra
**Aprovar legenda**, com o símbolo recortado da planta, o texto da linha e a proposta da IA. As
propostas com 80% ou mais de confiança já vêm escolhidas; as outras esperam. Para cada linha,
escolha o equipamento, "Não usar" ou "Decidir depois", e marque "Levantar de novo agora" para usar
o que aprovou. As decisões ficam no projeto (e no arquivo .qto), valem nos levantamentos seguintes,
com ou sem IA, e vão para o Histórico; linha decidida não volta para a IA. Para mudar de ideia,
abra Aprovar legenda pelo resumo: as linhas decididas antes também aparecem lá.

Se o equipamento da linha não está no catálogo (por exemplo, um detector multicritério),
escolha **+ Novo equipamento**: abre uma caixa já com o nome do dispositivo, sem a descrição da
instalação ("DETECTOR MULTICRITÉRIO", e não "DETECTOR MULTICRITÉRIO INSTALADO NA LAJE EM CAIXA
OCTOGONAL…"). Confira o nome e salve: o equipamento entra no catálogo, a linha fica ligada a ele
e o símbolo dela passa a ser procurado na planta nos próximos levantamentos. O nome é sempre
cortado antes da instalação, mesmo que você escreva a descrição inteira. As regras também tentam
reconhecer a linha só pelo nome do dispositivo, quando o texto inteiro atrapalha (um "MÓDULO
MONITOR … PRÓXIMO AO EQUIPAMENTO COMANDADO" parecia módulo de comando).

Vão para o servidor recortes da planta em volta de cada achado, os textos ao lado e os nomes
dos equipamentos; a planta inteira, o nome do projeto e o dos arquivos não vão. Hoje a IA é o
Gemini no plano grátis do Google: nesse plano, o Google pode usar o conteúdo enviado para
melhorar os produtos dele. Os achados duvidosos vão uma segunda vez, para um modelo mais
forte. Sem conexão, sem ativação, com o computador desativado pelo administrador ou com a IA
gratuita sobrecarregada, a etapa é feita por regras e o resumo diz o motivo.

### IA simulada (teste, sem internet)

Em **Levantamento automático → Agentes e limites**, o Inspetor e o Leitor de legenda têm a opção
**IA simulada (teste)**. Ela serve para testar o fluxo da IA (lotes, revisão dos duvidosos,
propostas da legenda, aprovação e resumo) sem internet, sem ativar o computador e sem gastar
nada. Ela não olha o desenho: no Inspetor, repete o parecer das regras; no Leitor de legenda,
sugere o equipamento do catálogo com mais palavras em comum com o texto da linha, e a sugestão
espera a sua aprovação como qualquer outra. O painel, o resumo e cada ocorrência mostram
**IA simulada** enquanto ela estiver em uso. Para o trabalho de verdade, volte para
**Agente de IA (servidor)** ou **Regras**.

### Agente de IA Claude (pago, fora da tela)

O código ainda tem o Inspetor pelo Claude, com a credencial no próprio computador, mas ele **não aparece
para escolher**: ninguém deve gerar custo pela tela. O que segue vale só para quem reativar a opção
no código (`stages.OCULTOS`). Sem ele,
tudo roda neste computador. Com ele, recortes da planta em volta de cada achado, os
textos ao lado e os nomes dos equipamentos vão para a Anthropic, um serviço externo e
pago. A planta inteira, o nome do projeto e o dos arquivos não vão.

1. Feche o programa e execute `INSTALAR_AGENTE.bat`, uma vez.
2. Entre na sua conta da Anthropic Console com `ant auth login`, que abre o navegador e
   não exige criar chave. O programa `ant` para Windows está em
   <https://github.com/anthropics/anthropic-cli/releases>. Outra opção é criar uma chave em
   <https://platform.claude.com/keys/api-keys> e guardá-la na variável de ambiente
   `ANTHROPIC_API_KEY` do Windows. A credencial fica neste computador: nunca passa pela
   tela, pelo banco nem pelo backup.
3. Abra o programa e, em **Levantamento automático → Agentes e limites**, escolha
   **Agente de IA** no Inspetor. Ajuste o tempo e o custo máximos por execução.

A escolha vale para o projeto aberto. Se o agente falhar, demorar demais ou for passar do
custo, a etapa é feita por regras e o resumo avisa. Com o agente, o resumo também mostra
quanto custou e onde ele discordou das regras. Se o serviço recusar um pedido, um modelo
de reserva da própria Anthropic responde no lugar.

## Buscar iguais

1. Abra a planta, clique **Buscar iguais** e escolha o equipamento.
2. **No PDF**, clique **Escolher amostra** e arraste um retângulo em volta de um
   único símbolo, sem texto nem tubulação. A amostra pode vir da planta ou da
   legenda. Em **Onde buscar**, limite a busca à área visível ou a uma região que
   você desenha. **No DXF**, selecione um bloco na planta antes de abrir a busca:
   os blocos iguais já vêm marcados. Confira a prévia e adicione.
3. Acompanhe os achados na planta. **Cancelar** encerra sem gravar nada.
4. Clique **Ver resultado**. Confirme um a um ou use **Confirmar todos acima de
   X%**. Ctrl+Z desfaz.

| Planta | O que a busca compara |
|---|---|
| DXF, ou DWG convertido | Nome e atributos do bloco. Não compara imagem |
| PDF com traços vetoriais | Traços do desenho, em qualquer rotação e em outras escalas |
| PDF escaneado, ou imagem dentro do PDF | Imagem: giros de 0, 90, 180 e 270 graus e tamanho até 10% diferente |

**Símbolo + texto** é opcional e usa a etiqueta ao lado do símbolo, como TM1 ou
DF-012. Etiqueta do mesmo padrão aumenta a semelhança. Etiqueta de outro
equipamento deixa o achado como **Divergente**, fora da confirmação em lote.

A **sensibilidade** da busca e o **limiar** da confirmação em lote ficam guardados
em cada projeto. Se aparecerem símbolos parecidos, aumente a sensibilidade; se
faltarem iguais, reduza. A semelhança mede o desenho. Ela não diz se o ponto conta
na obra: marque legendas e detalhes repetidos como áreas excluídas.

**As buscas são acumulativas:** marcações e decisões antigas permanecem. Para
comparar o reconhecimento bruto com a versão anterior, crie um projeto novo com
o mesmo PDF e a mesma amostra. Não use um levantamento já corrigido para medir
a qualidade do motor.

## Conferir as ocorrências

O painel **Ocorrências** lista os pontos da página aberta. Ao selecionar um item,
uma barra aparece no rodapé do painel com **Confirmar**, **Excluir** e **⋯**, que
reúne Reabrir, Observação, Aplicar equipamento ativo e Detalhes. O alvo de cada
item centraliza o ponto na planta e o destaca.

| Com a lista em foco | Ação |
|---|---|
| ↑ e ↓ | Percorrem a lista e mostram o ponto na planta |
| C | Confirma a seleção |
| Del | Exclui a seleção da contagem; o histórico fica guardado |
| Esc | Limpa a seleção |
| Shift + clique ou Shift + seta | Seleciona um intervalo |
| Ctrl + clique ou Espaço | Soma ou tira um item da seleção |
| Enter | Centraliza o item na planta |

Para conferir em sequência, filtre por **Pendentes**: depois de C ou Del, o próximo
item já fica selecionado. Ctrl+Z desfaz.

## Importar várias plantas de uma vez

Em **Importar plantas**, escolha vários arquivos; o botão da pasta, ao lado, traz uma pasta
inteira, com as subpastas; e dá para arrastar arquivos ou pastas para a janela. Uma planta só
pergunta o pavimento como sempre. Várias chegam numa lista única, com o pavimento (e a
disciplina, quando há mais de uma) lido do nome de cada arquivo, como na seção seguinte, para
corrigir antes de importar:

- Desmarque o que não vai entrar. Uma planta com o mesmo nome de outra do projeto já vem
  desmarcada, e o que não é PDF, DXF ou DWG fica de fora, com aviso.
- **Outro…** pede o nome de um pavimento novo, que entra no fim do prédio (mude a posição
  depois, pelo menu **⋯** da planta).
- As plantas entram uma depois da outra, com o andamento (“Importando 3 de 12”) e o botão
  **Parar depois desta planta**. No fim, abre a planta do primeiro pavimento e, numa tela
  larga, a lista de plantas fica aberta para conferir. Um resumo diz o que não entrou e por
  quê (arquivo ilegível, já está no projeto…), e cada pavimento tipo lido no título é
  confirmado em seguida, um de cada vez.

São até 100 plantas por vez.

## Plantas e quantidades por pavimento

Ao importar, o sistema sugere o pavimento pelo código do arquivo e pergunta se está
certo. Em `SDAI-EX-1005-TER-R00`, o quarto trecho indica o pavimento:

| Código | Pavimento |
|---|---|
| TER | Térreo |
| PV1, PAV1, 1º Pavimento | Pavimento 1 |
| SS1, SUB1 | Subsolo 1 |
| MEZ | Mezanino |
| TIP, TIP1, Tipo 2 | Pavimento tipo, Pavimento tipo 1, Pavimento tipo 2 |
| COB | Cobertura |

Outros nomes, como Casa de máquinas, entram em **Outro…**, com a posição na ordem.

- Em **Projetos e arquivos**, as plantas ficam em uma pasta por disciplina (**SDAI**…) e,
  dentro dela, em um grupo por pavimento. Pastas e grupos abrem e fecham. A disciplina vem
  do código do arquivo (`BC-SDAI-PE-1000…`); sem código, vai para a única disciplina em uso.
  Para trocar o pavimento ou a pasta de uma planta, arraste-a para outro grupo ou pasta, ou
  use o menu **⋯** dela.
- Em **Quantidades**, o filtro mostra todos os pavimentos ou um só. Com todos, cada
  pavimento tem seu subtotal, e o total do projeto fica no fim. O botão ao lado do
  filtro troca a lista por uma matriz: equipamentos nas linhas e pavimentos nas colunas.
- **A seta ao lado de Finalizar** exporta seguindo o filtro, e o menu avisa o que vai sair. O Excel traz a aba
  **Por pavimento**, com uma seção para cada um.
- **Pavimento tipo:** ao importar, o sistema lê o título da planta e o do carimbo. Com
  “PLANTA BAIXA - TIPO 1 DO 7° PAVIMENTO ATÉ 10° PAVIMENTO”, ele pergunta se a planta é o
  Pavimento tipo 1, do 7º ao 10º pavimento, contando 4 vezes, e diz onde leu (no título, no
  carimbo ou nos dois). Confirme ou corrija o pavimento, o intervalo e as vezes; **Fechar**
  deixa a planta como foi importada. Se outro pavimento do projeto já vale para os mesmos
  andares, a planta é sugerida nele. O intervalo preenche as vezes, que podem ser menos (só
  os pavimentos ímpares, por exemplo), e põe o tipo na sequência do prédio, no lugar do
  primeiro pavimento dele: Térreo, Tipo 1 (1º ao 10º), Tipo 2 (11º ao 20º), Cobertura. Ficam
  de fora a projeção do tipo na planta do térreo, “ver planta do pavimento tipo” e a legenda
  (“condulete tipo E”).
- Sem o título, ou numa planta importada antes, escolha o pavimento no filtro de
  **Quantidades** e clique no botão **×1** ao lado: diga de qual a qual pavimento ele vale e
  quantas vezes conta, ou use **Ler na planta**. Se a planta chama o pavimento de outro jeito
  (Pavimento tipo 1, e ele era só Pavimento tipo), **Ler na planta** oferece o nome dela, para
  todas as plantas do pavimento. Use 1, sem intervalo, para voltar a contar uma vez.
- O pavimento tipo diz sempre quais pavimentos atende, para não ser confundido com um só: o
  intervalo (**7º ao 10º**) aparece na lista de plantas e no título da planta aberta. As vezes
  só aparecem quando o intervalo não as diz (**2º ao 10º ×5**, só os pares, ou **×2**, sem
  intervalo).
- No filtro de **Quantidades**, o tipo do 7º ao 10º vira os pavimentos que ele atende:
  **Pavimento 7**, **Pavimento 8**, **Pavimento 9** e **Pavimento 10**, cada um com o que a
  planta tem, contado uma vez. Se um deles também tem planta própria, o do tipo diz de qual é
  (**Pavimento 1 (Tipo 1)**). Acima da tabela, os botões 7º 8º 9º 10º trocam de um pavimento
  para outro, com uma frase dizendo que a mesma planta vale para todos eles, e o botão ao lado
  do filtro mostra **×1** (o pavimento conta uma vez) e continua mudando o tipo. A exportação
  segue a escolha (só o **Pavimento 8 (Tipo 1)**, por exemplo).
- Em **Todos os pavimentos**, o tipo do 7º ao 10º é uma pasta, como na lista de plantas: a
  linha **Tipo 1** traz o total dos 4 e, aberta, uma linha para cada pavimento (Pavimento 7,
  8, 9 e 10), que abre nas quantidades da mesma planta. Na matriz, cada um desses pavimentos
  tem a sua coluna, e na aba **Por pavimento** do Excel, cada um sai separado
  (**Pavimento 7 (Tipo 1)**). Se um desses pavimentos também tem planta própria, ou está em dois
  tipos, um aviso pede para conferir. Com menos vezes que andares (só os pares, por exemplo) ou
  sem intervalo, não dá para saber quais são: o tipo fica num item só no filtro, num bloco só
  com o total das repetições e numa coluna só na matriz.
- O total do projeto, o cabeçalho, a coluna Total da matriz e a exportação contam todos os
  pavimentos. No Excel, o repetido que
  fica num bloco só ganha, na aba **Por pavimento**, as colunas Repetições, Total confirmados e
  Total pendentes; cada pavimento repetido ganha a sua aba (**Tipo 1 (1º ao 10º)**) e
  **Critérios e arquivos** lista os repetidos. As ocorrências não são copiadas: conferir e
  corrigir continua sendo na planta única.

O pavimento vale para o arquivo inteiro: em um PDF com vários pavimentos, separe as
páginas antes de importar. A repetição e o intervalo são do pavimento, pelo nome: uma planta
que entra nele passa a contar as mesmas vezes.

## Onde estão os recursos

| Recurso | Acesso | Comportamento |
|---|---|---|
| Levantamento automático | Barra da planta | Conta os equipamentos, confere e separa o que precisa de revisão |
| Desfazer um levantamento | Levantamento automático → Levantamentos anteriores → Ver resumo | Volta tudo ao que era antes dele |
| Limpar levantamento da planta | Setinha ao lado de Levantamento automático | Zera a contagem da planta aberta: pontos do levantamento e marcados à mão. Pede confirmação; os desenhos ensinados ficam em Meus símbolos e o Histórico guarda cada ponto |
| Buscar iguais | Ferramentas → Busca | Acha os símbolos iguais a uma amostra; no DXF, escolhe blocos por nome e atributos, com prévia |
| Símbolo + texto | Ferramentas → Busca | Acha símbolos pela etiqueta ao lado ou confere os pontos já marcados |
| Precisão | Ferramentas → Busca | Sensibilidade, limiar e medição com gabarito |
| Áreas excluídas | Ferramentas → Busca | Desenhar, redesenhar ou remover áreas por página |
| Meus símbolos | BQ → Avançado | Aplicar ou excluir as amostras guardadas no projeto, inclusive as aprendidas das marcações à mão |
| Cadastrar equipamento | Ferramentas → Biblioteca | Incluir um item no catálogo. Em **Símbolo → Selecionar na planta**, clique no desenho (ou arraste em volta dele) na planta aberta: o levantamento já procura os iguais. Um desenho que já é de outro equipamento é recusado, e um nome parecido com um do catálogo (Acionador PNE e Acionador de emergência PNE) pede confirmação |
| Juntar equipamentos | Ferramentas → Biblioteca | Equipamento cadastrado em dobro: pontos, desenhos e decisões da legenda passam para o que fica, e o repetido sai do catálogo. Ponto repetido no mesmo lugar sai da contagem |
| Gerenciar plantas e projetos | Ferramentas → Arquivo | Renomear, remover, arquivar e restaurar |
| Detalhes do arquivo | Ferramentas → Arquivo | Critérios da leitura, layers e texto do PDF |
| Confirmar em lote | Ocorrências → Confirmar todos acima de X% | Confirma os pendentes da página com a semelhança pedida |
| Importar plantas, histórico | Projetos e arquivos, no menu da esquerda, ou arrastar as plantas para a janela | Uma planta, várias de uma vez ou uma pasta inteira (botão ao lado), conferidas numa lista só. Em projeto vazio, os botões de importar ficam no centro da tela |
| Equipamento da marcação | Barra de Marcar (tecla C) | Vale também para Aplicar equipamento ativo |
| Pavimento da planta | Projetos e arquivos → ⋯ da planta, ou arrastar | Muda o grupo da planta e os totais de cada pavimento |
| Pavimento tipo e repetições | Ao importar, pelo título da planta e pelo carimbo; ou Quantidades → um pavimento no filtro → botão ×1 | De qual a qual pavimento ele vale e quantas vezes conta; **Ler na planta** busca no título e no carimbo e oferece o nome da planta. Os pavimentos atendidos aparecem um a um no filtro e como botões acima da tabela, para ver e exportar um só, numa pasta do tipo em Todos os pavimentos e numa coluna cada na matriz; cada repetido tem sua aba no Excel; o total e a exportação contam todos |
| Disciplina da planta | Projetos e arquivos → ⋯ da planta, ou arrastar para a pasta | Muda a pasta da planta (SDAI, CFTV…) |
| Exibir marcações, estilo e tamanho | Barra da planta → Personalizar marcadores | Muda só a aparência |
| Tamanho do texto, dados e backup | BQ, no cabeçalho | Ver pasta fixa, criar/baixar ZIP e importar base anterior |

Na planta, a roda do mouse amplia e reduz, e dois cliques com o botão do meio
encaixam a planta inteira na tela.

Ctrl+K encontra essas ações pelos mesmos nomes. Algumas têm só atalho: **Ctrl+S** registra
o projeto como salvo (tudo já é gravado na hora) e salva o backup `.bak`, **E** exclui pontos
clicando na planta e **Del** exclui os selecionados na lista.

## Backup do levantamento (.bak)

O `.bak` guarda o levantamento inteiro do projeto, com as plantas, num arquivo que você salva
onde quiser no seu computador.

- **Ctrl+S:** pergunta onde salvar o `.bak`, com o nome do projeto, a data e a hora
  (`Obra 2026-12-28 14h30.bak`). Fechar a janela não perde nada: o projeto continua salvo,
  só o backup fica sem gravar.
- **Finalizar** (botão principal da barra da planta) → **Salvar**: a janela Salvar como do Windows
  abre para a planilha e, em seguida, na mesma pasta, para o `.bak`, os dois com o mesmo nome.
  Vale qualquer lugar, até a Área de Trabalho. Se o navegador pedir um clique a mais para a
  segunda janela, aparece o botão **Salvar backup**. Se ainda houver pontos para revisar, avisa
  antes (a planilha traz só os confirmados). A finalização fica no Histórico com os totais do momento.
- **Reabrir:** Gerenciar plantas e projetos → aba Projetos → **Importar projeto (.qto ou .bak)**.
  Se o projeto ainda existe, escolha entre criar uma cópia ou substituir o atual (com backup
  completo antes).

A seta ao lado de Finalizar tem as outras exportações: só o Excel do pavimento escolhido em
Quantidades, ou JSON.

Num navegador sem a janela de salvar do Chrome e do Edge, os arquivos vão para a pasta Downloads.

## Compartilhar um projeto com um colega

Os dados ficam em cada computador; para passar um projeto adiante, use um arquivo `.qto`.

- **Exportar:** Ferramentas → Gerenciar plantas e projetos → aba Projetos → **Exportar projeto**.
  O `.qto` leva o projeto inteiro: plantas, ocorrências, áreas excluídas, símbolos, regras,
  levantamentos automáticos com os pareceres, histórico e os equipamentos cadastrados que ele usa.
- **Importar:** na mesma aba, **Importar projeto (.qto)**, cole o caminho do arquivo e confira.
  Tudo é verificado antes de entrar: formato, caminhos, SHA-256 de cada arquivo e se cada dado é
  mesmo do projeto do pacote.
- **Se o projeto já existe neste computador**, o programa pergunta:
  - **Criar uma cópia** (padrão): entra como "Nome (cópia)", com identificadores novos; o atual
    não muda.
  - **Substituir**: o projeto atual passa a ser o do arquivo. Antes, um backup completo é criado.
    Não substitui enquanto houver levantamento automático rodando nesse projeto.

O `.qto` e o `.bak` têm plantas de cliente: envie só por canais da empresa. Os dois estão no `.gitignore`.

## Áreas de exclusão

Desenhe sobre legendas, carimbos e detalhes repetidos. A prévia mostra quantos
pontos ativos serão excluídos, incluindo confirmados e marcações manuais.
**Nada muda antes de aplicar a prévia.** Depois de aplicar, esses registros ficam
excluídos e o histórico registra as alterações.

A área bloqueia detecções vetoriais/de imagem, reaplicação da biblioteca,
validação textual, contagem CAD e novos pontos manuais. Não é possível reabrir ou
confirmar pontos dentro dela. O critério espacial é o **centro** da ocorrência.
A área vale só para a página onde foi desenhada.

Remover ou redesenhar uma área não reabre pontos anteriores automaticamente.
Depois de remover, revise a lista Excluídos e reabra somente os pontos corretos.
A amostra do símbolo pode ser retirada da legenda; as ocorrências encontradas
dentro de áreas excluídas não entram no levantamento.

## Prévia CAD

A prévia consulta o CAD original, incluindo layers desligados/congelados e
visibilidade de conjuntos ancestrais. Exclui candidatos fora da página,
em áreas bloqueadas ou já rejeitados. Mostra reclassificações e quantos blocos
entram como pendentes. Você pode inspecionar a seleção antes de aplicar.

**Confirmações antigas em regiões inválidas/layers ocultos não somem em silêncio.**
A prévia informa quantos desses pontos serão reabertos e sairão do total quando
você aplicar a revisão. Se os dados mudarem depois da prévia, a aplicação é
recusada; gere outra prévia. Um original CAD alterado também impede a aplicação.
Blocos, XREFs e símbolos explodidos mantêm os limites de importação anteriores.

## Projetos e plantas

Arquivar projeto o remove da lista de trabalho e bloqueia novas alterações.
Restaurar libera a edição novamente. O projeto, as plantas e a auditoria continuam
guardados. Exportar um projeto arquivado pela API continua permitido.

Remover planta retira suas ocorrências dos totais e das próximas exportações,
sem apagar o original ou suas marcações. Restaurar recompõe os totais com os
estados que estavam salvos. Reimportar o mesmo arquivo não duplica a planta;
restaure a existente pelo gerenciador.

## Backup e recuperação

**Ajustes → Dados e backup → Criar backup ZIP** gera uma cópia consistente do
banco e de todos os arquivos, incluindo projetos arquivados, plantas removidas,
amostras e recortes. Enquanto a cópia é gerada, as alterações do aplicativo
aguardam sua conclusão. O ZIP contém manifesto com tamanhos e SHA-256. Os backups
anteriores não são incluídos dentro de cada novo ZIP.

Baixe o ZIP e guarde uma cópia em outro local. Os backups locais ficam na
subpasta `backups` da pasta fixa. Não são enviados automaticamente à nuvem.

Para restaurar, inicie o aplicativo em uma pasta de dados **nova e vazia**:

```bat
INICIAR_BAUEN_QUANTITATIVOS.bat --data-dir "C:\BAUEN_Recuperado"
```

Abra Dados e backup, informe o caminho local do ZIP e confira a prévia. A
restauração valida o conteúdo e ajusta os caminhos das plantas para o novo local.
Ela não sobrescreve ou mescla bases com levantamentos existentes. O ZIP do
aplicativo não é um backup de projetos.

Ao abrir, o programa copia o banco para `backups\auto` e guarda as **5 últimas cópias**.
Elas têm só o banco, sem as plantas, que não mudam depois de importadas. Para voltar a uma
delas, feche o programa e troque `quantitativos.sqlite3` pela cópia escolhida. Se a cópia
falhar (disco cheio, por exemplo), o programa abre assim mesmo e registra o erro no console.

O banco existente recebe um backup completo antes da atualização do seu
esquema antigo. A importação de pasta anterior preserva a origem e a verifica,
incluindo os SHA-256 dos originais.

## Segredos

A chave da Anthropic e a `service_role` do Supabase nunca entram no repositório nem no
instalador. A chave da Anthropic fica só nos secrets do Supabase; a `service_role`, só no `.env`
do computador do admin (modelo em [.env.example](.env.example)). O `.gitignore` já cobre `.env`,
`supabase/.env*`, chaves (`*.key`, `*.pem`, `*.pfx`), projetos exportados (`*.qto`) e backups do levantamento (`*.bak`).

```sh
python scripts/verificar_segredos.py               # repositório: reprova valores de chave
python scripts/verificar_segredos.py --bundle DIR  # instalador: reprova até a palavra service_role
```

O build do instalador roda o segundo comando e para se encontrar algo. Se aparecer uma chave real,
revogue-a no painel do serviço antes de apagar o arquivo: o histórico do Git guarda a cópia.

## Servidor (Supabase)

O Supabase guarda só o porteiro da IA e os arquivos de atualização: 4 tabelas pequenas, as funções
`ativar` e `ia` e o bucket `atualizacoes`. Não há login. Cada computador é ativado com um código de
uso único, e o admin pode desativá-lo a qualquer momento. A função `ia` usa o plano grátis do Gemini
(Google AI Studio), sem custo, e confere os limites antes de cada chamada. No plano grátis, o Google
pode usar os recortes enviados para melhorar os produtos dele. Para publicar e administrar,
veja [supabase/README.md](supabase/README.md) e `python scripts/admin.py --help`.

O app fala com o servidor pela ativação (**Ajustes → IA e ativação**) e pelo Inspetor
**Agente de IA (servidor)**; veja [IA do servidor BAUEN](#ia-do-servidor-bauen-opcional-sem-custo).
O Inspetor e o Leitor de legenda podem usar a IA do servidor.

## Testes e limites

Veja [docs/VALIDACAO_v0.13.1.md](docs/VALIDACAO_v0.13.1.md),
[CHANGELOG.md](CHANGELOG.md) e [docs/API.md](docs/API.md).

```sh
python -m unittest discover -s tests -v
node tests/test_markers.js
node tests/test_viewport.js
node tests/test_modules.mjs
```

`TESTAR_MOTOR.bat` executa a suíte Python completa e grava `logs/testes.log`.
Os testes de navegador exigem Playwright/Chromium e as dependências Python:

```sh
node tests/test_review_ui.js
node tests/test_management_ui.js
node tests/test_engine_ui.js
node tests/test_symbol_text_ui.js
node tests/test_floors_ui.js
node tests/test_survey_ui.js
node tests/test_menus_ui.js
node tests/test_legenda_ui.js
```

Os testes de gestão e motor iniciam servidores temporários reais e não alteram seus projetos.
Use `BAUEN_PYTHON` para apontar o Python correto, quando necessário.

A comparação vetorial continua determinística. A leitura nova usa um modelo de
OCR pré-treinado; nenhum treinamento específico para BAUEN foi feito. A bancada com gabaritos
humanos completos continua disponível em [docs/AVALIACAO.md](docs/AVALIACAO.md).
Ainda faltam esses gabaritos para medir desempenho em campo. A versão atual não
faz detecção universal de dispositivos, integração ativa com o Orçamentos ou medição
de cabos.

As melhorias propostas para as próximas versões, com prioridade, esforço e status, estão em
[docs/SUGESTOES.md](docs/SUGESTOES.md).

Os guias LEIA_PRIMEIRO foram consolidados no CHANGELOG; os relatórios de versões
anteriores permanecem como registros históricos. Este README é a referência atual.
