# Validação da entrega · 13/10/2026

Ambiente de execução: Linux, Python 3.12. Bibliotecas diretas: Flask 3.1.2, Waitress 3.0.2, PyMuPDF 1.26.6, ezdxf 1.4.4, openpyxl 3.1.5.

## Testes executados

`python -m unittest discover -s tests -v` — **8 testes de integração aprovados**.

| Teste | Evidência verificada |
|---|---|
| PDF, revisão, persistência e exportação | PDF com duas páginas (uma rotacionada), PNG válido, palavras extraídas sem contagem, marcação pendente, confirmação, conflito de versão, reabertura do banco, total XLSX/JSON e exclusão |
| Validação e duplicidade | Mesmo arquivo recusado no projeto, coordenadas fora da planta/NaN/bool recusadas, categoria inexistente, proteção de origem por header/host, arquivo inválido sem pasta órfã |
| CAD | Nove INSERTs finais: bloco com atributo, matriz 2×3, aninhado com rotação/escala, layer congelado; coordenada WCS esperada (100,110), herança de layer, classificação obrigatória |
| Fluxo DWG | Arquivo com cabeçalho sintético encaminhado a awaiting_conversion sem conversor; vínculo posterior de DXF válido preserva identidade do original. NÃO é conversão real DWG |
| Transação em lote | Uma versão obsoleta cancela todo o lote; ocorrência anterior do lote não fica parcialmente atualizada |
| Segurança de exportação | Nomes, disciplinas e observações começando com fórmula não geram células executáveis no Excel |
| Contagem automática | PDF sintético com cinco símbolos vermelhos completos é contado a partir de uma única amostra, sem aceitar o símbolo preto geometricamente igual nem o símbolo vermelho incompleto; a busca limitada à região retorna quatro ocorrências e substitui o cálculo anterior. DXF confirma automaticamente oito INSERTs ao selecionar bloco/layer |
| Piloto de aprendizado | Dois recortes PDF, um positivo e um negativo, persistem com equipamento/página; status agrupa cobertura e o ZIP exporta manifesto e ambas as imagens |

Verificação de sintaxe: `node --check bauen/static/app.js` e compilação dos módulos Python aprovadas.

## PDF real anexado

`OUR-CNT-EX-1005-TER-R00.pdf` foi submetido à rota real de importação por cliente de testes Flask, renderizado em SVG e conferido visualmente por uma rasterização de controle.

- 1 página, 2384 × 1684 pontos.
- 962 palavras posicionadas extraídas.
- Prévia PNG otimizada de 271.235 bytes.
- SHA-256 do original: `5e8f6d7659ec106f78b69d9812e6af71b94ab1cd53f8405f9991bfeadc89d5cc`.
- Zero ocorrências criadas automaticamente sem uma amostra. A legenda não é transformada em quantidade por texto.
- O PDF incluído em `exemplos` é uma cópia sem alteração do original. Nenhum quantitativo técnico final dessa obra foi certificado.

## Verificações pendentes

- Interação visual completa em navegador (zoom, seleção, layout responsivo e tema) não foi automatizada neste ambiente porque não havia controle de navegador compatível disponível. A renderização do PDF foi inspecionada, o que não substitui o ensaio da interface.
- Iniciadores `.bat`, dependências e navegador no Windows do usuário.
- ODA File Converter instalado, conversão de DWG real e comparação do DXF resultante com o original.
- CAD reais com XREFs, blocos dinâmicos, proxies, fonts externas, legendas e conjuntos de fabricantes.
- Modelo treinado por disciplina, autenticação de equipe e operação na rede interna: ainda não implementados. A versão atual faz comparação local de cor e forma com amostra indicada pelo operador.

## Ensaio de aceitação no computador de destino

1. Instalar e abrir o sistema com o BAT. Criar um projeto de teste.
2. Importar o PDF de exemplo. Conferir zoom e navegação; marcar dois símbolos reais e um de legenda.
3. Confirmar os dois reais; excluir o da legenda. Fechar e abrir novamente: estados e posições devem persistir.
4. Exportar Excel: resumo deve somar 2; excluídos deve conter 1 ocorrência.
5. Importar CAD_TESTE_9_BLOCOS.dxf em um projeto separado: conferir 9 candidatos pendentes e avisos de XREF/conjunto.
6. Revisar manualmente quais devem representar unidades, classificar e confirmar apenas os escolhidos.
7. Importar um DWG real, vincular sua conversão DXF, conferir equivalência visual e comparar o total com um levantamento de referência.

Os passos de exemplo são ensaios a executar pelo usuário, não resultados já observados no Windows.
