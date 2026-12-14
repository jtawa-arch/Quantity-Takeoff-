# Inventário de ações da interface · v0.19

Situação em 14/12/2026. Cada ação foi usada no navegador, em um projeto de teste com
um PDF vetorial e um DXF, e a busca também na planta Ourânia Térreo.

**A proposta foi aprovada e aplicada no mesmo dia.** As tabelas guardam o retrato de
antes: onde a ação aparecia, o problema e a recomendação. O resultado está em
[Como ficou](#como-ficou), com as diferenças em relação à proposta.

"Ctrl+K" é a busca de ações do cabeçalho. Ela só aciona os botões que já existem, por
isso aparece aqui como atalho, e não como segundo lugar.

## 1. Menu Ferramentas

| Nº | Ação | Onde aparecia | Funciona? | Problema | Lugar único | Recomendação |
|---|---|---|---|---|---|---|
| 1 | Meus símbolos | Ferramentas; menu lateral; Ctrl+K | Sim | Dois botões para a mesma janela | Ferramentas → Biblioteca | **Manter**; sai o ícone do menu lateral |
| 2 | Agentes da prancha | Ferramentas; Ctrl+K | Parcial | Só acha símbolo com código escrito ao lado e etiqueta já cadastrada. Na Ourânia, que não tem códigos, achou 0. Não lê DXF | Levantamento automático | **Juntar** |
| 3 | Símbolo + texto · TM1/TM2 | Ferramentas; janela Buscar iguais; janela Agentes; Ctrl+K | Sim | Três entradas para a mesma janela | Ferramentas → Busca | **Manter**; saem os botões de dentro das outras janelas |
| 4 | Precisão do motor | Ferramentas; Ctrl+K | Parcial | Mede acertos contra um gabarito, mas não altera a busca. Quem altera são a sensibilidade e o limiar, que ficam em outras telas e já são salvos por projeto | Ferramentas → Busca → Precisão | **Corrigir**: a janela reúne sensibilidade, limiar e medição |
| 5 | Validar textos | Ferramentas; Ctrl+K | Sim | Faz parte do que Símbolo + texto faz. Só PDF. Ignora de saída a faixa direita e a de baixo da folha | Símbolo + texto | **Juntar** |
| 6 | Trocar equipamento ativo | Ferramentas; seletor do painel; Ctrl+K | Sim | Repete o seletor | Seletor Equipamento ativo | **Remover** do menu |
| 7 | Excluir ponto (E) | Ferramentas; atalho E; barra de Ocorrências; Del | Sim | Mesma função do botão Excluir. O atalho E não dispara enquanto se digita (testado em 3 campos) | Barra de Ocorrências | **Remover** do menu; ficam os atalhos E e Del |
| 8 | Pranchas | Ferramentas; Ctrl+K | Parcial | Depende de um acervo à parte, que não está instalado: só mostra uma instrução. O nome se confunde com Plantas. O contador começava em 32 (corrigido) | Importar planta | **Remover** do menu; o acervo aparece em Importar planta quando estiver instalado. "Planta" passa a ser o único nome |
| 9 | Referências | Ferramentas; janela Meus símbolos vazia; Ctrl+K | Sim | Duas entradas. O contador, 11, confere com as amostras | Ferramentas → Biblioteca | **Manter**; sai o botão de dentro da outra janela |
| 10 | Cadastrar equipamento | Ferramentas; Ctrl+K | Sim | Aceitava o mesmo nome duas vezes (corrigido) | Ferramentas → Biblioteca | **Manter** |
| 11 | Piloto IA | Ferramentas; Ctrl+K | Parcial | Guarda recortes e gera um ZIP, mas nenhuma busca usa esses exemplos. Só PDF | Levantamento automático | **Juntar**; os exemplos já salvos continuam no banco |
| 12 | Áreas excluídas | Ferramentas; Ctrl+K | Sim | Nenhum. Busca, biblioteca, contagem CAD e marcação manual respeitam a área | Ferramentas → Busca | **Manter** |
| 13 | Gerenciar plantas | Ferramentas; Ctrl+K | Sim | Nome parecido com o botão Gerenciar do painel, que abre os projetos | Ferramentas → Arquivo | **Juntar** com a 20: uma janela, com Plantas e Projetos |
| 14 | Detalhes do arquivo | Ferramentas; Ctrl+K | Sim | Descrevia a busca antiga (corrigido para novas importações) | Ferramentas → Arquivo | **Manter** |

## 2. Painel esquerdo, cabeçalho e menu lateral

| Nº | Ação | Onde aparecia | Funciona? | Problema | Lugar único | Recomendação |
|---|---|---|---|---|---|---|
| 15 | Abrir Projetos e arquivos | Menu lateral; botão do cabeçalho; + das abas; Ctrl+K | Sim | Três botões para o mesmo painel | Menu lateral, que passa a abrir e fechar | **Juntar** |
| 16 | Escolher o projeto | Cabeçalho | Sim | Nenhum | Cabeçalho | **Manter** |
| 17 | Importar planta | Painel; tela vazia; Ctrl+K | Sim | Dois botões visíveis ao mesmo tempo em projeto vazio | Painel Projetos e arquivos | **Juntar**: em projeto vazio aparece só o do centro |
| 18 | Abrir uma planta | Lista do painel; abas; Shift + roda | Sim | Nenhum: a lista traz todas, as abas só as abertas | Como está | **Manter** |
| 19 | Pavimento da planta | Menu ⋯ da planta; arrastar | Sim | Nenhum | Painel Projetos e arquivos | **Manter** |
| 20 | Gerenciar projetos | Botão Gerenciar do painel; Ctrl+K | Sim | Ver a 13 | Ferramentas → Arquivo | **Juntar** com a 13 |
| 21 | Novo projeto | Painel; Ctrl+K | Sim | Nenhum | Painel Projetos e arquivos | **Manter** |
| 22 | Equipamento ativo | Painel; barra de marcação; janela Buscar iguais | Sim | O mesmo seletor aparece em três telas; mudar em uma muda nas outras | Painel e barra de marcação | **Manter**: o painel costuma ficar fechado durante a marcação |
| 23 | Histórico | Painel; Ctrl+K | Sim | Não dizia quem fez a alteração nem por quê (corrigido) | Painel Projetos e arquivos | **Manter** |
| 24 | Salvar | Painel; Ctrl+S; Ctrl+K | Sim | Tudo já é gravado na hora; o botão só registra o horário | Ctrl+S | **Remover** o botão |
| 25 | Ajuda | Menu lateral; menu BQ; Ctrl+K | Sim | Dois botões | Menu lateral | **Remover** do menu BQ |
| 26 | Tamanho do texto; Dados e backup | Menu BQ; Ctrl+K | Sim | Nenhum | Menu BQ | **Manter** |
| 27 | Exportar Excel e JSON | Cabeçalho; Ctrl+K | Sim | Nenhum | Cabeçalho | **Manter** |

## 3. Barra da planta

| Nº | Ação | Onde aparecia | Funciona? | Problema | Lugar único | Recomendação |
|---|---|---|---|---|---|---|
| 28 | Buscar iguais | Barra; janela Meus símbolos vazia; Ctrl+K | Sim | Duas entradas | Ferramentas → Busca | **Manter**, no novo lugar; a barra fica com o Levantamento automático |
| 29 | Marcar (C) | Barra; menu lateral; atalho C; Ctrl+K | Sim | Dois botões | Barra da planta | **Manter**; sai o ícone do menu lateral |
| 30 | Navegar (V) e Selecionar (S) | Barra; atalhos | Sim | Nenhum | Barra da planta | **Manter** |
| 31 | Desfazer e refazer | Barra; Ctrl+Z e Ctrl+Y; Ctrl+K | Sim | Nenhum | Barra da planta | **Manter** |
| 32 | Aparência das marcações | Barra; "Exibir marcações" no menu BQ | Sim | Opções do mesmo assunto em dois menus | Barra da planta | **Juntar**: "Exibir marcações" vem para cá |
| 33 | Modo foco e Tela cheia de apresentação | Barra; Ctrl+K (foco) | Sim | Parecidos, mas diferentes: o foco esconde os painéis; a apresentação usa a tela inteira | Barra da planta | **Manter** |
| 34 | Zoom e Ajustar | Barra de zoom; roda; dois cliques do botão do meio | Sim | Nenhum | Barra de zoom | **Manter** |
| 40 | Levantamento automático | Barra; Ctrl+K | Sim | Nenhum. Já faz o trabalho da 2; falta tirar a entrada antiga do menu | Barra da planta | **Manter** |

## 4. Painel de Quantidades e Ocorrências

| Nº | Ação | Onde aparecia | Funciona? | Problema | Lugar único | Recomendação |
|---|---|---|---|---|---|---|
| 35 | Abrir e fechar o painel | Seta do painel; menu lateral; Ctrl+K | Sim | Dois botões | Seta do painel | **Remover** o ícone do menu lateral |
| 36 | Filtro de pavimento e matriz | Painel | Sim | Nenhum | Painel | **Manter** |
| 37 | Confirmar | Barra de seleção; atalho C na lista | Sim | Nenhum | Barra de seleção | **Manter** |
| 38 | Confirmar todos acima de X% | Painel | Sim | Nenhum | Painel | **Manter** |
| 39 | Reabrir, Observação, Aplicar equipamento ativo, Detalhes | Menu ⋯ da barra de seleção | Sim | Nenhum | Menu ⋯ | **Manter** |
| 41 | Próxima planta, na fila de revisão | Painel, só quando há o que revisar em outra planta | Sim | Nenhum | Painel | **Manter** |

## Pontos conferidos

| Ponto | Resultado |
|---|---|
| Contadores do menu | Referências: 11 no menu, 11 no servidor. Pranchas: 0 e 0; antes aparecia 32 por um instante a cada abertura |
| Atalho E durante a digitação | Não dispara na busca de ocorrências, no Ctrl+K nem no cadastro de equipamento. Fora dos campos, ativa Excluir ponto |
| Áreas excluídas | Com a legenda excluída, Buscar iguais passou de 7 para 6 achados e informou 1 fora. A biblioteca deu o mesmo resultado. A marcação manual dentro da área foi recusada |
| Precisão do motor | Não altera a busca. Sensibilidade e limiar já ficam salvos por projeto desde esta versão |

## Como ficou

- **Barra da planta:** Navegar, Marcar e Selecionar; **Levantamento automático**; Ferramentas.
- **Ferramentas**
  - **Busca:** Buscar iguais, Símbolo + texto, Precisão, Áreas excluídas
  - **Biblioteca:** Meus símbolos, Referências, Cadastrar equipamento
  - **Arquivo:** Gerenciar plantas e projetos, Detalhes do arquivo
- **Menu lateral:** Projetos e arquivos, Ajuda.
- **Ctrl+K:** as mesmas ações, com os mesmos nomes do menu.

Diferenças em relação à proposta:

| Nº | Diferença | Por quê |
|---|---|---|
| 2 e 11 | Agentes da prancha e Piloto IA saíram da tela. As rotas do servidor e os exemplos salvos continuam; o ZIP dos exemplos fica em Levantamento automático → Agentes e limites | Nada do que foi guardado se perde |
| 4 | Sensibilidade e limiar mudam só em Precisão. As outras janelas mostram o valor e dizem onde mudar. Em Ocorrências, o X% de "Confirmar todos acima de X%" continua editável | Ali o valor faz parte da própria ação |
| 5 | Conferir os pontos já marcados virou uma opção de Símbolo + texto, junto com as etiquetas do projeto | São as mesmas etiquetas |
| 8 | Importar do acervo fica em Projetos e arquivos, e só aparece com o acervo instalado | Sem ele, o botão não fazia nada |
| 13 e 20 | O nome é Gerenciar plantas e projetos | A janela tem as duas abas |
| 15 | O X do painel também saiu. O ícone do menu lateral abre e fecha | Dois botões faziam o mesmo |
| 17 | Sem planta aberta, a ferramenta avisa o que falta e abre Projetos e arquivos | Antes abria uma janela com outro botão de importar |

O teste `tests/test_menus_ui.js` confere os menus e falha se uma ação ganhar um segundo
lugar.
