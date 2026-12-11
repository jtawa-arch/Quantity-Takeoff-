# Motor v0.12.0: mudanças e evidência

## O que mudou

O vetor anterior comparava principalmente traduções de paths ou traços com a
mesma orientação. A nova comparação considera segmentos e curvas individuais,
mesmo que o exportador tenha unido os paths, invertido os segmentos ou usado um
comando retângulo no lugar de quatro linhas.

Âncoras geométricas estimam a rotação contínua e escala entre 0,80 e 1,25. A
posição relativa de todo o conjunto é conferida, com correspondência um a um e
cobertura por quantidade e comprimento. A comparação do interior rejeita certos
contornos com elementos extras. Pintura invisível é ignorada e preenchimentos
são distinguidos de contornos.

Trechos retos de conexão que continuam além da amostra podem ser retirados da
comparação, mesmo quando estão partidos em vários comandos PDF. Diâmetros que
ligam pontos de um mesmo contorno curvo são preservados. Essa regra geométrica
não interpreta a função do elemento no projeto e pode falhar em padrões novos.

A imagem continua complementando vetores e símbolos bitmap. Uma contradição
vetorial local com cobertura suficiente impede reintroduzir aquele símbolo
apenas pela correlação da imagem. Rotação, escala, erro geométrico e cobertura
ficam nos atributos das novas ocorrências, inclusive na exportação JSON.

## Comparação com a v0.11 original

Mesmos parâmetros, código de geração do caso sintético e PDF original para o
recorte real. Posições esperadas definidas separadamente das previsões, associação
um a um dentro da tolerância em pontos PDF. Nenhum banco de usuário foi alterado.

| Caso | Motor | Versão | TP | FP | FN |
|---|---|---|---:|---:|---:|
| Sintético: 8 dispositivos | Vetor | 0.11.0 | 1 | 1 | 7 |
| Sintético: 8 dispositivos | Vetor | 0.12.0 | 8 | 0 | 0 |
| Sintético: 8 dispositivos | Vetor + imagem | 0.11.0 | 5 | 2 | 3 |
| Sintético: 8 dispositivos | Vetor + imagem | 0.12.0 | 8 | 0 | 0 |
| Recorte ICDA: 5 dispositivos | Vetor | 0.11.0 | 3 | 0 | 2 |
| Recorte ICDA: 5 dispositivos | Vetor | 0.12.0 | 5 | 0 | 0 |
| Recorte ICDA: 5 dispositivos | Vetor + imagem | 0.11.0 | 3 | 0 | 2 |
| Recorte ICDA: 5 dispositivos | Vetor + imagem | 0.12.0 | 5 | 0 | 0 |

TP = acerto; FP = falso positivo; FN = omissão. Os relatórios JSON contêm
previsões brutas, tempo de execução, parâmetros e hashes dos módulos do motor.
Tempo é de uma execução no ambiente Linux e não estima desempenho no PC Windows.

**Limite da evidência:** são dois casos de desenvolvimento, usados também para
ajustar as regras. O recorte real foi inspecionado visualmente pelo assistente,
sem certificação humana. Os cinco centros aproximados e a tolerância de 2 pt
estão em `benchmarks/icda_recorte.json`, vinculados ao SHA-256 do original.
Não há anotação completa da prancha, comparação externa reservada ou estimativa
da precisão do acervo inteiro. Os 32 PDFs permanecem referências sem rótulos
completos. Uma pessoa precisa revisar o gabarito antes de usá-lo como validação
operacional.

## Reproduzir

Na pasta do aplicativo com as dependências instaladas:

```bat
.venv\Scripts\python.exe scripts\comparar_motor.py --saida resultado-novo.json
```

Para reexecutar a versão anterior extraída em outra pasta:

```bat
.venv\Scripts\python.exe scripts\comparar_motor.py --motor-root "C:\BAUEN_v011" --saida resultado-anterior.json
```

A saída não pode existir. O comando não modifica os PDFs ou o banco. O caso
sintético é gerado a partir de coordenadas fixas; metadados/IDs do PDF gerado
podem produzir hashes distintos entre execuções, sem alterar sua geometria.
Os resultados desta entrega estão em `benchmarks/resultado_v0.11.0.json` e
`benchmarks/resultado_v0.12.0.json`.

## Usar com levantamentos existentes

O banco não muda de esquema nesta versão. A pasta fixa e as amostras existentes
são reutilizadas. Buscas são acumulativas e preservam decisões/ocorrências
anteriores. Para comparar o motor bruto, crie outro projeto com o mesmo PDF.
Uma nova busca não limpa falsos positivos antigos automaticamente.

A biblioteca usa a comparação geométrica nova, inclusive entre folhas de tamanhos
diferentes. Todos os seus candidatos ficam pendentes. Amostras preto/cinza,
hipóteses rotacionadas/escaladas, mínimas e incompletas exigem revisão. O score
continua sendo semelhança sem calibração probabilística.

## Limites técnicos

- O vetor exige primitivas compatíveis; PDF rasterizado usa imagem, cuja busca
  continua com rotações de 90 graus. Rotação vetorial contínua não equivale a
  OCR ou detector universal de equipamento.
- Mudanças grandes de escala, espelhamento, oclusão, corte, nova simbologia,
  texto convertido em curvas e segmentação diferente de uma mesma curva podem
  exigir outra amostra ou marcação manual.
- A conferência do contexto é geométrica e local. Não identifica salas, pavimentos,
  função técnica do dispositivo, legenda ou carimbo por significado. Use áreas
  excluídas para controlar esses trechos.
- A amostra precisa ter de 3 a 160 primitivas e comprimento suficiente. O detector
  anterior permanece como fallback nas seleções não suportadas.
- Há limite de 16.000 propostas distintas e 500 resultados vetoriais por busca.
  A interface informa limitação e pede uma região menor. Busca e importação ainda
  são síncronas e podem ocupar a aplicação em PDFs grandes.
- Não houve treino de rede neural, alteração na leitura de blocos CAD nem medição
  de cabos. Python 3.14 e inicializadores Windows seguem sem validação nativa.
