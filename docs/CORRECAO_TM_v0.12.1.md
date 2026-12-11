# Correção TM1/TM2 no arquivo HSBC

O usuário relatou que selecionar um TM1 recuperava cerca de quatro dispositivos
e nenhum TM2. O fluxo da v0.12 procurava repetições da amostra; não fazia a leitura
dos códigos nesse mesmo comando. A validação textual anterior era separada.

No PDF recebido, os rótulos TMn não aparecem na extração nativa de palavras:
estão representados graficamente. O OCR anterior, executado na área da planta
(até 84% da largura), retornou 9 rótulos: 2 TM1, 6 TM2 e 1 TM3. Isso é uma medição
da rotina de OCR separada, não uma reprodução da seleção exata feita pelo usuário.

A v0.12.1 lê os códigos curtos em recortes maiores, separa letras e ícones e cruza
os códigos com contornos detectados por outra análise. A busca é de família TM#,
por isso o sufixo 2 não precisa ser idêntico ao da amostra TM1. Não deduz montagem
ou altura apenas pelo número de tomadas. As regras do projeto continuam definindo
o significado do sufixo e as categorias compatíveis.

## Resultado observado no arquivo fornecido

Leitura da página completa, magenta, pela interface real com OCR instalado:

| Código | Rótulos candidatos | Símbolo + texto | Somente texto | Ambíguos | RJ45 candidatos |
|---|---:|---:|---:|---:|---:|
| TM1 | 67 | 62 | 4 | 1 | 67 |
| TM2 | 20 | 19 | 1 | 0 | 40 |
| TM3 | 5 | 5 | 0 | 0 | 15 |
| Total | 92 | 86 | 5 | 1 | 122 |

A prévia não gravou marcações. Ao aplicar incluindo texto sem símbolo, foram
salvas **91 posições pendentes / 121 RJ45 pendentes**, mantendo a associação
ambígua fora da gravação. Nenhum equipamento foi confirmado automaticamente.
A exportação por código e o recarregamento da base foram conferidos.

Foram informados também 43 contornos auxiliares sem código associado. Eles
podem incluir legendas, detalhes, contornos internos e falsos candidatos;
**não significam 43 equipamentos omitidos** e não foram gravados como equipamentos.

## Conferência visual e limites

Os recortes dos 92 rótulos lidos foram inspecionados pelo assistente. O relatório
[PDF marcado](BAUEN_HSBC_Conferencia_TM_v0.12.1.pdf) traz a página original com
anotações e o resumo da execução. O original permanece intacto em
`benchmarks/hsbc/original.pdf`, com hash em `fonte.json`; o relatório bruto está
em `resultado_v0.12.1.json`, no mesmo diretório.

Não houve levantamento manual exaustivo da prancha nem anotação independente de
todas as posições reais. Portanto, os números acima não medem precisão/recall e
não comprovam ausência de omissões. O modelo OCR é pré-treinado; não foi treinado
com essa planta. A associação é geométrica local e não comprova a função técnica
do símbolo. Todos os candidatos exigem conferência.

OCR pode falhar em texto muito sobreposto, rasurado, outra cor, escala ou
simbologia. A opção preto/cinza pode exigir uma área menor. A leitura tem limites
de 80 tiles e 2.400 recortes; uma análise parcial é avisada. TM# usa os limites de
sufixo da regra existente (padrão 1 a 8). Códigos AP/W não são ativados por essa
busca RJ45. A rotina não transforma automaticamente a amostra em um classificador
de todos os equipamentos de qualquer disciplina.

## Reexecutar o caso

Com Playwright/Chromium e as dependências Python instaladas:

```sh
BAUEN_REAL_PDF=/caminho/para/benchmarks/hsbc/original.pdf BAUEN_PYTHON=/caminho/do/python node tests/test_symbol_text_ui.js
```

O teste cria uma base temporária, abre o navegador, importa a planta, analisa,
inspeciona uma posição, aplica as pendências, recarrega e confere a exportação.
Sem `BAUEN_REAL_PDF`, gera um pequeno caso sintético TM1/TM2/TM3.
