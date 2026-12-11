# Validação v0.9.1

- 5 testes novos de histórico: desfazer/refazer com avanço de versões; salvamento e reabertura; atualização de campos distintos em lote; rollback integral em conflito; validação de categorias/estados/campos; proteção contra recriação de contagem duplicada.
- 8 testes existentes da aplicação e 1 teste anterior de marcação manual passaram.
- Teste existente do viewport passou; sintaxe JavaScript e Python conferida.
- Chromium real: Ctrl+Z/Ctrl+Y repetidos; inclusão e exclusão de pontos; alterações em lote de estado; observações; invalidação da sequência de refazer após nova ação; Ctrl+S com requisição de ponto atrasada; persistência após recarregar; painel à direita; recolher/expandir; modo foco; dimensões de desktop, notebook e celular.
- Inspeção visual dos painéis e da área de planta renderizados.

Os testes usam PDF sintético para aferição das quantidades. Não certificam contagens de uma obra real nem alteram a precisão do reconhecimento automático.
Os atalhos e a interface foram executados em Chromium/Linux; os arquivos BAT mantêm o fluxo Windows existente, com Python 3.12, e não foram executados em Windows neste ambiente.
