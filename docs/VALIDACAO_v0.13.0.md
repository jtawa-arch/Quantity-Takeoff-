# Validação da v0.13.0 — 26/11/2026

## Resultado

- Python: 97 testes executados; 95 passaram e 2 foram ignorados por ausência do
  PDF Lorena, já ausente no pacote anterior. Acervo de referência presente nessa rodada.
- Pacote principal extraído sem acervo: verificação separada; os cinco testes de
  acervo são ignorados quando o complemento não está instalado.
- JavaScript: `test_modules.mjs`, `test_viewport.js` e `test_markers.js` passaram.
  O primeiro usa um DOM simulado, sem navegador: verifica inicialização de todos
  os módulos, arquivo PDF, ações manuais, fechamento do formulário no envio da
  tarefa, disponibilidade do estado da interface, prevenção de envio duplicado
  e conclusão. Isso não substitui conferência visual.
- Sete testes novos de tarefas verificam zoom/leitura durante cálculo bloqueado,
  edição concorrente preservada com resultado antigo recusado, PDF original
  modificado, cancelamento sem gravação, fila limitada, compatibilidade com busca
  síncrona em outra requisição e restrição das rotas aceitas.
- O acervo opcional tem 32 originais e suas prévias, com hashes preservados. As
  imagens de simbologia usam somente `bauen/static/reference_library`.

## Caso real HSBC

Executado pela API Flask com OCR local real, importação em base temporária,
tarefa de prévia, carregamento de detalhe durante cálculo, aplicação das
pendências e exportação JSON. Os valores observados são os mesmos da 0.12.1:

| Código | Rótulos candidatos | Símbolo + texto | Somente texto | Ambíguos | Posições pendentes gravadas | RJ45 pendentes |
|---|---:|---:|---:|---:|---:|---:|
| TM1 | 67 | 62 | 4 | 1 | 66 | 66 |
| TM2 | 20 | 19 | 1 | 0 | 20 | 40 |
| TM3 | 5 | 5 | 0 | 0 | 5 | 15 |
| Total | 92 | 86 | 5 | 1 | 91 | 121 |

43 contornos auxiliares sem código associado foram informados e não gravados.
Não representam 43 equipamentos necessariamente omitidos. Nenhuma marcação foi
criada na prévia e nenhum ponto foi confirmado automaticamente.

Nessa execução, o detalhe do zoom carregou em **0,194 s durante o OCR**. A análise
e aplicação levaram cerca de 45,3 s neste ambiente. São observações de uma execução,
não uma promessa de tempo no computador do usuário. Etapas e resultados estão em
[VALIDACAO_v0.13.0.json](VALIDACAO_v0.13.0.json).

O teste compara candidatos da versão anterior, não precisão ou recall. Não existe
um gabarito humano exaustivo independente dessa prancha. A 0.13 mantém o algoritmo
da 0.12.1; a melhoria comprovada aqui é permitir a leitura da planta durante a busca.

## Limites da verificação

Os testes visuais de navegador da 0.13 **não foram executados**. O navegador
remoto não conseguiu alcançar o servidor local; a revisão automática recusou
uma tentativa de instalar um navegador alternativo. A implementação foi validada
por testes de módulos isolados e de API, sem captura visual nova. Os testes de
navegador permanecem no pacote para execução em um ambiente com Playwright/Chromium.
Os resultados de navegador registrados para a 0.12.1 são históricos.

Instaladores BAT no Windows e Python 3.14 não foram executados nesta sessão.
A instalação continua com Python 3.12 de 64 bits. Tarefas e prévias em memória
não sobrevivem à reinicialização do servidor. Cancelar durante cálculo aguarda
uma etapa segura; após iniciar a transação final, não desfaz dados já gravados.

## Reexecutar

```sh
python -m unittest discover -s tests -v
node tests/test_modules.mjs
node tests/test_viewport.js
node tests/test_markers.js
python scripts/verify_v013_hsbc.py
```

O último comando imprime um relatório e não modifica o original nem a base do
usuário. Um caminho novo como argumento salva uma nova cópia JSON; arquivos
existentes não são sobrescritos. Sem o acervo opcional, cinco testes dependentes do acervo
são ignorados explicitamente; a importação das próprias plantas continua coberta.
