# Bancada de precisão na interface

O acesso fica em Ferramentas → Precisão → Medir com um gabarito e na busca Ctrl+K.
O fluxo completo está no README; a CLI de `docs/AVALIACAO.md` continua compatível.

## Persistência e independência

As tabelas `quality_ground_truth` e `quality_runs` são aditivas. Uma base anterior
recebe backup antes da criação das tabelas. Gabaritos e avaliações não têm rotas
de edição ou exclusão. A auditoria registra a criação e seus hashes. O backup
SQLite já usado pelo aplicativo inclui as novas tabelas e seus snapshots.

Cada gabarito associa arquivo SHA-256, página, dimensões e categoria às posições
completas declaradas pelo revisor. IDs de arquivo/projeto podem mudar entre
instalações; o PDF e a categoria precisam corresponder. PDF ausente, dimensão
incompatível, escopo incompleto ou coordenadas inválidas impedem avaliar.

Os gabaritos locais ficam disponíveis entre projetos, pois a aplicação é de
usuário único. O projeto de referência não pode avaliar a si próprio. A importação
mantém a proveniência e a declaração originais. O revisor também declara que as
previsões foram obtidas independentemente. Referências automáticas não são
admitidas por padrão: exigem declaração explícita de revisão integral.

Uma avaliação salva versão, tolerância, origens, etapa, gabarito e snapshot das
previsões. O JSON de download inclui as duas entradas e o resultado. Reexecutar
`evaluate(document['ground_truth'], document['predictions'], tolerance, sources)`
reproduz as métricas posicionais. Editar o levantamento depois não altera o teste.

## Resultados brutos e revisados

O modo bruto recusa previsões do escopo que já foram alteradas (`version > 1`)
ou descartadas. A classificação revisada permite medi-las e avisa que a taxa não
representa o motor bruto. Somente `pdf-auto` e/ou `pdf-text` entram na bancada da
interface. Detecções fora dos escopos são informadas separadamente e não pontuadas.

Cada correspondência exige categoria e proximidade dentro da tolerância em
pontos PDF. Uma duplicata é falso positivo. Uma posição de referência sem detecção
é omissão. Uma categoria sem previsão não desaparece do relatório. Denominadores
vazios resultam em taxa indefinida, sem atribuir 100% por ausência de exemplos.

FP/omissões podem ser localizados no visualizador. O guia visual não grava nem
altera ocorrências. O Excel oferece resumo, escopos e IDs de erros; o JSON contém
todas as posições para reprodução. Textos exportados ao Excel são neutralizados
contra fórmulas, seguindo a exportação principal.

## Execução com progresso

`POST /tasks` aceita `/projects/:id/quality/evaluate`. O cálculo libera a trava
como as buscas da 0.13. Alterar dados durante a medição invalida o resultado com
409; cancelar antes da transação impede salvar um relatório parcial. Um resultado
terminado pode ser recuperado no painel de tarefas ou na lista de avaliações.

O formulário permite importar gabaritos de até 10 MB; snapshots individuais são
limitados a 20 MB. As referências ficam no banco e não precisam do acervo opcional.
