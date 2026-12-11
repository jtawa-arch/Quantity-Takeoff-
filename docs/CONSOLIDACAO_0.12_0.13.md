# Objetivos 0.12 + 0.13 — versão consolidada 0.13.1

A 0.13.0 já incluía o motor geométrico da 0.12, rotação e o avaliador de linha de
comando. Esta consolidação acrescenta a bancada operacional na interface, a
persistência dos testes e a rastreabilidade entre gabarito e previsões.

| Objetivo original | Situação nesta versão | Evidência / uso |
|---|---|---|
| Gabarito de duas ou três pranchas conferidas manualmente | Fluxo disponível; referência humana aguardando identificação | Ferramentas → Precisão do motor → Guardar gabarito conferido |
| Acertos, falsos positivos, omissões, precisão e recall | Implementado, com F1 e associação um a um | Avaliar projeto atual; relatórios por página/equipamento |
| Rotação vetorial 0°, 90°, 180°, 270° | Preservada e revalidada | Três páginas sintéticas, quatro orientações por página; motor geometry-v2 |
| Medir antes de ajustar limiares | Critérios guardados; limiares preservados | Snapshot imutável e comparação entre avaliações equivalentes |
| Documentação e histórico organizados | Preservado e atualizado | README, API, arquitetura e CHANGELOG |
| Frontend em módulos | Preservado e ampliado | quality.js com ações explícitas, sem sobrescrever controles anteriores |
| Busca sem bloquear o visualizador, com progresso | Preservado; avaliação também usa tarefas | Fila, progresso, cancelamento e revalidação antes de gravar |
| Acervo separado e referências sem duplicação | Preservado | Complemento opcional BAUEN_Acervo_32_Pranchas.zip |

## O que permanece necessário para medir em campo

O usuário confirmou que possui um levantamento conferido e vai indicar qual é.
Ainda são necessários original/revisão da prancha, páginas e equipamentos
conferidos por inteiro e as posições corretas. Somente o total por equipamento
não informa quais candidatos são falsos positivos e quais dispositivos faltaram.

A identificação do revisor registra uma declaração; não prova por si só que a
conferência humana ocorreu. Resultados sintéticos e a repetição dos 92 candidatos
TM no HSBC são regressões de software, não um gabarito completo daquele projeto.
As métricas do motor real devem ser calculadas depois de receber essa referência.

Para preparar outras pranchas, o próprio aplicativo permite marcação manual,
conferência, congelamento do gabarito e exportação. Escopos são página + categoria;
conferir uma categoria não certifica todas as disciplinas da folha.
