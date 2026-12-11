# Correções da barra lateral v0.9.2

Problemas identificados no código anterior:
- O botão Projetos apenas alternava a classe do painel. O modo foco mantinha esse painel oculto independentemente dessa classe.
- A ação de resultados preservava a aba anterior, sem garantir que as quantidades fossem exibidas.
- A biblioteca sem amostras apenas mostrava uma mensagem temporária, sem abrir um fluxo para ensinar o primeiro símbolo.
- O destaque da barra permanecia no primeiro ícone, independentemente da ação acionada.

Correções: abertura explícita dos destinos, compatibilidade com modo foco, orientação acionável quando faltam projeto/planta/amostras, nomes nos ícones e indicação de ação ativa. Nenhuma alteração no esquema do banco ou no motor de reconhecimento.

Validação no Chromium, com PDF sintético e banco temporário:
- Clique real nos quatro botões da imagem; cliques repetidos no botão Projetos.
- Criação de projeto e importação pelo seletor de arquivos a partir das orientações da barra.
- Abertura de painéis recolhidos e ocultos pelo modo foco.
- Marcação manual ativada pelo botão +, com ponto salvo no banco.
- Quantidades exibidas após a aba Ocorrências ter sido selecionada.
- Biblioteca vazia com botão para ensinar; fluxo real até o modo de seleção de amostra.
- Biblioteca preenchida com amostra de teste armazenada no banco, sem simular a API.
- Ajuda, rótulos ao passar o mouse e comportamento em tela estreita.
- Regressão dos atalhos Ctrl+Z/Y/S, confirmação de salvamento, persistência e painel lateral.

Testes do navegador sem exceções JavaScript. Os testes não certificam contagens de projetos reais. Inicializadores Windows mantidos; não executados em Windows neste ambiente.
