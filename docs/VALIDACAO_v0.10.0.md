# Validação da interface v0.10.0

Data: 06/11/2026. Ambiente: Chromium headless, Flask e banco SQLite temporário.

## Fluxos verificados

- Projeto novo, importação PDF e recolhimento do painel de arquivos.
- Marcação manual contínua; desfazer/refazer inclusão e exclusão.
- Correções em lote, estados diferentes, notas e invalidação da cadeia de refazer.
- Ctrl+S aguarda gravações pendentes; auditoria e persistência após recarregar.
- Quantidades à direita, recolhimento do painel e modo foco.
- Menus por mouse e teclado, seleção de equipamento e busca por Ctrl+K.
- Esc fecha a busca sem abandonar o modo foco.
- Biblioteca de símbolos e formulário de validação de nomenclaturas.
- Seleção de categoria e opções avançadas no diálogo Buscar iguais.
- Tema, tamanho de texto, exibição de marcações e downloads Excel/JSON.
- Layouts 1600x900, 1366x768 e 390x844 sem rolagem horizontal da página.

Nenhum erro JavaScript nos fluxos automatizados concluídos.
Inspeção visual interna: área de trabalho, menus, tema claro e tela estreita.

## Escopo

O motor e o esquema de dados não foram alterados. O ensaio do diálogo de busca
valida a configuração e a passagem para seleção de amostra; não representa uma
nova medição de precisão de reconhecimento. Execução nativa dos .bat no Windows
não realizada. Arquivos .bat preservados em CRLF.
