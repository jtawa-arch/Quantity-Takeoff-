# Validação v0.9.0

Verificação em Python 3.12 e Chromium headless, com banco temporário separado do pacote.

- 8 testes existentes da aplicação: importação, validação, CAD, persistência e exportações.
- 4 testes existentes de renderização gráfica v0.8.
- 1 teste novo de marcação manual: estados explícitos, duplicatas, páginas, reabertura, Excel/JSON, exclusão e auditoria.
- Teste JavaScript existente de viewport: descarte de respostas antigas, alinhamento e liberação de imagens.
- Navegador real: importação de PDF de duas páginas; cliques consecutivos com atraso simulado de rede; coordenadas após zoom; Ctrl+Z; excluir ponto; marcação pendente; arrastar sem adicionar ponto; troca de página; exportação; recarregamento; modo foco; temas claro/escuro; largura móvel; ausência de exceções JavaScript.
- Falha simulada no salvamento: o ponto recusado não é adicionado ao total e a interface mantém um aviso para conferência.
- Inspeção visual da interface renderizada em desktop e celular.

O teste automatizado de contagem usa uma planta sintética para permitir aferição exata das coordenadas e totais. Não certifica o levantamento de uma obra real nem a precisão da busca automática.

Os arquivos BAT mantêm o fluxo de execução local existente e usam CRLF. Não foram executados em Windows neste ambiente; o instalador exige Python 3.12.
