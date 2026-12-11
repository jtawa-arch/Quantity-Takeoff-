# BAUEN Quantitativos v0.4.2 — busca vetorial com maior cobertura

Esta atualização trabalha especificamente no reconhecimento de símbolos repetidos no PDF; não é apenas uma alteração visual.

## O que mudou

1. **Segunda busca geométrica tolerante:** a busca rigorosa da v0.4.1 continua. Uma segunda busca compara os tipos de traços, cor próxima, dimensões e posições relativas, admitindo pequenas diferenças de exportação, coordenadas ou escala. Um símbolo só entra como candidato se múltiplos traços conferirem.
2. **Traços horizontais/verticais:** agora também são analisados pela segunda busca, sem divisão por zero.
3. **Repetir a amostra sem apagar contagens:** uma nova busca com outra amostra adiciona somente candidatos ainda não registrados. Marcas confirmadas e rejeitadas são preservadas.
4. **Dois símbolos próximos permanecem separados:** a filtragem de duplicidades usa distâncias reais da folha em pontos, proporcionais ao tamanho da amostra. A tolerância anterior estava em fração da página e podia eliminar equipamentos distintos em folhas grandes.
5. **Conferência de segurança:** os candidatos encontrados apenas pela comparação tolerante entram como *pendentes* para conferência, não como quantidades confirmadas automaticamente.
6. **Identificação de versão:** cabeçalho, terminal e API informam v0.4.2.

## Testes reproduzíveis no PDF Lorena R01

PDF: `LORN-AUT-LO-1004_-TERR-R01.pdf` (fornecido para análise; **não incluído** neste pacote).

- Para o recorte azul `(1109,1426)-(1126,1443)` nas coordenadas da página exibida: a busca da v0.4.1 encontrou 8 candidatos; a v0.4.2 mantém esses 8. Não foi observado ganho neste recorte específico.
- Para o recorte verde `(629,1130)-(647,1149)`: a v0.4.1 encontrou 27 candidatos, e a v0.4.2 encontrou 36, ou **9 candidatos a mais** (aumento de 33% na cobertura do detector para essa seleção).
- Também passaram testes sintéticos com PDFs rotacionados 270°, símbolos com pequenas diferenças de geometria e cor e dispositivos próximos que antes poderiam ser confundidos por duplicidade.
- **Atenção:** candidatos não são um quantitativo auditado. Alguns podem estar na legenda ou representar outra ocorrência. Confirmar, rejeitar e exportar apenas após revisão.

## Como instalar e preservar seus dados

1. Feche o CMD da v0.4.1.
2. Extraia o v0.4.2 em uma **pasta diferente** e execute `INSTALAR.bat` seguido de `INICIAR_BAUEN_QUANTITATIVOS.bat`.
3. Confirme `Local · v0.4.2` no topo. Se mostrar versão anterior, feche todas as janelas anteriores; a porta 8765 não permite duas instâncias.
4. Se quiser continuar os levantamentos antigos, com ambos os programas fechados, copie a pasta `data` da v0.4.1 para dentro da pasta da v0.4.2. Faça backup da pasta de origem antes de copiar. **Nunca apague o banco anterior.** Se preferir, importe o PDF novamente em um projeto novo.
5. Selecione um símbolo exato e use **Quantificar automaticamente**. Para achar uma variante que escapou, repita a busca selecionando outra ocorrência do mesmo equipamento. **A segunda busca soma candidatos novos; não sobrescreve a primeira.**
6. Confirme os pontos novos pendentes e rejeite símbolos da legenda antes de exportar.

## Limites e testes não realizados

- Não há detector universal treinado; a busca é geométrica e ainda pode omitir variações estruturais grandes ou elementos pretos muito semelhantes ao desenho arquitetônico.
- Os testes de reconhecimento e conciliação passaram neste ambiente. A integração Flask, o navegador no Windows e os BAT não puderam ser executados aqui, porque Flask/Waitress não estavam instalados nem disponíveis para download.
- Para validar em produção, execute os testes do diretório `tests` no Windows depois de instalar as dependências e faça um levantamento conferido.
