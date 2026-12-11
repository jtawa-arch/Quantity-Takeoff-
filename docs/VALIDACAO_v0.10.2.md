# Validação da entrega — 26/11/2026

## Ambiente e resultado

- Linux, Python 3.12.14, dependências de `requirements.txt` em ambiente isolado.
- **56 testes Python executados: 54 passaram, 2 pulados. Nenhuma falha.**
- Testes Node de visibilidade de marcadores e ciclo do detalhe de zoom passaram.
- Teste de interface com Playwright/Chromium passou em 1440, 1100, 900, 650 e
  375 px de largura, incluindo temas e fonte ampliada.
- Fluxo adicional com Flask + Waitress reais passou: criar projeto, importar PDF
  pela interface, executar reconhecimento, exibir pendentes, confirmar um ponto e
  exportar JSON. Nenhum erro de JavaScript ou resposta HTTP de erro nesse fluxo.
- Sintaxe JavaScript verificada com `node --check`.

Na cópia original, a suíte existente executou 48 testes: 45 passaram, 1 falhou
pela expectativa fixa `v0.8.0` e 2 foram pulados. O teste de nomenclatura agora
completa suas verificações de aplicação opt-in, auditoria e idempotência.

## Regressões principais

| Cenário | Resultado |
|---|---|
| Seis símbolos pretos idênticos, com uma cópia representando a legenda | 6 candidatos com evidência dos dois motores, 6 pendentes, 0 confirmados |
| Mesmo cenário em cinza | 6 candidatos, 6 pendentes, 0 confirmados |
| Excel desses cenários | Nenhuma linha de item no quantitativo confirmado; 6 linhas em Pendências |
| JSON desses cenários | `items` vazio; ocorrências pendentes com motivo de revisão |
| Confirmar manualmente uma ocorrência e buscar novamente | 1 unidade confirmada; decisão preservada, sem duplicata |
| Símbolos coloridos exatos e biblioteca entre arquivos | Regressões anteriores passaram; biblioteca continua pendente |
| Limites 0,92 / 0,96 / forma 0,90 e veto de revisão | Política conservadora verificada |
| 1.800 pendentes na mesma área visível | Todos os 1.800 marcadores exibidos, sem corte |
| 1.800 pendentes + 2.000 confirmados + seleção no último | Todos os pendentes e o selecionado exibidos; aviso dos demais |
| Mover a visualização para fora das ocorrências | Marcadores fora da área não são desenhados; aviso recalculado |
| Desligar Exibir marcações | Marcadores e aviso ocultos |
| Versão em página, health, JSON e Excel | Mesmo valor de `bauen.__version__` |
| Avaliador com duplicatas, falso positivo e omissão | TP/FP/FN e precisão/recall/F1 conferidos contra resultados conhecidos |
| Pareamento ambíguo | Cardinalidade máxima conferida em 50 casos pequenos contra busca exaustiva |
| Gabarito incompleto, pendente ou automaticamente rotulado sem revisão | Criação recusada |
| SHA-256/página/dimensão incompatível | Avaliação recusada |
| CLI e preservação do gabarito | Criação/avaliação passam; sobrescrita recusada |

## Limites da validação

Os dois testes pulados precisam do PDF Lorena, ausente do pacote recebido.
Os arquivos BAT e o instalador não foram executados no Windows. O instalador
continua usando Python 3.12; Python 3.14 não foi validado nesta entrega.

Os testes rotulados desta entrega são sintéticos. Não existe neste pacote um
levantamento real completo revisado que permita publicar uma taxa de precisão
de campo. Os testes de integridade do acervo não certificam quantitativos.

O limite de densidade nunca descarta pendentes da área visível, portanto páginas
com milhares deles ainda podem exigir mais processamento do navegador. Marcadores
exatamente sobrepostos continuam compartilhando a mesma posição; a lista de
ocorrências permite revisá-los individualmente.

Confirmações históricas não são alteradas; revise as automáticas de preto/cinza
das versões anteriores. Zonas de legenda e revisão CAD seguem no roteiro da
próxima etapa. Não houve treino de IA ou alteração dos limiares dos detectores.
