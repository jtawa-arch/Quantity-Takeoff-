# Validação da v0.11.0 — 26/11/2026

## Resultado

- **73 testes Python executados: 71 passaram, 2 pulados. Sem falhas.**
- Linux, Python 3.12.14, dependências de `requirements.txt` em ambiente isolado.
- Testes Node de marcadores e detalhe de zoom passaram.
- Regressão de interface passou em cinco larguras (1440, 1100, 900, 650 e 375 px),
  incluindo fonte ampliada, temas, seleção e redimensionamento.
- Teste de gestão com Playwright/Chromium e servidores Flask/Waitress reais passou,
  incluindo baixar um backup e restaurá-lo em uma segunda instância vazia.
- Nenhum erro de JavaScript ou resposta HTTP de erro no fluxo de interface testado.
- Sintaxe dos arquivos JavaScript e compilação dos módulos Python verificadas.

## Casos verificados

| Área | Evidência verificada |
|---|---|
| Migração | Colunas adicionadas a uma base no esquema antigo; IDs e decisões preservados; backup anterior criado |
| Pasta fixa | Mesmo caminho em reinicializações; override explícito respeitado |
| Importação antiga | Pasta completa copiada; origem preservada; caminhos dos originais corrigidos no novo banco |
| Zonas | Desenho pela interface, prévia sem gravação, impacto em confirmados/manuais, aplicação e persistência após recarregar |
| Zonas por página | Zona na página 0 não bloqueia ponto na página 1 |
| Proteção do total | Ponto dentro de área excluída não pode ser criado, reaberto, confirmado ou restaurado por Ctrl+Z/API |
| Filtros do motor | Busca PDF real, biblioteca e nomenclatura ignoram as regiões excluídas |
| Edição de áreas | Versão antiga/impacto alterado recusados; redesenhar/remover não reabre pontos anteriores |
| CAD | Prévia obrigatória; layers ocultos e conjuntos ancestrais invisíveis não são confirmados |
| CAD legado | Confirmados ocultos continuam intactos na prévia e só saem dos totais ao aplicar a revisão explicitamente |
| CAD fora da planta | Coordenadas fora dos limites e exclusões anteriores não são confirmadas |
| Integridade CAD | Original alterado depois da prévia impede confirmação |
| Prévia obsoleta | Mudança em uma ocorrência invalida a prévia CAD; nenhum lote parcial é salvo |
| Projetos | Renomear, arquivar, bloquear edição e restaurar; exportação de arquivado preservada |
| Plantas | Renomear, remover dos totais e restaurar com os mesmos IDs/estados; original mantido |
| Exportação | Plantas removidas fora do resumo, JSON, ocorrências e totais; zonas/removidos informados nos critérios |
| Regra W | Desativada por padrão; ativação por projeto preservada no reinício; botões Ativar/Desativar operados na interface |
| Backup consistente | Edição concorrente aguarda a conclusão do snapshot; cópia contém o estado anterior e arquivos correspondentes |
| Restauração | Banco, plantas, marcações e zonas recuperados; planta removida preservada como removida |
| Importação interrompida | Falha simulada na instalação do banco desfaz a troca dos arquivos; origem intacta |
| Proteção de dados | Destino com projetos ou catálogo personalizado impede mesclagem/substituição |
| Corrupção | ZIP inválido, hash/tamanho incorreto, travessia de diretórios e original alterado em pasta antiga recusados |
| Regressões anteriores | Monocromáticos pendentes, exportação segura, histórico, idempotência, 1.800 pendentes visíveis e avaliador de precisão preservados |

## Fluxo real de interface

O teste cria um projeto temporário e importa um PDF sintético com três símbolos
vermelhos. A busca encontra os três. Desenhar e aplicar uma área sobre uma cópia
leva o total confirmado de 3 para 2, com persistência após recarregar a página.

O teste renomeia/remove/restaura a planta e renomeia/arquiva/restaura o projeto,
mantendo o total correto. Ativa e desativa W na configuração de nomenclaturas.
Gera e baixa o backup pelo navegador.

Em seguida importa um DXF com dois dispositivos visíveis e um oculto. A prévia
não altera o total. Após inspeção e aplicação, confirma apenas os dois visíveis.
Uma segunda instância restaura o backup anterior: recupera o projeto, sua planta,
a área e o total de 2. Os diálogos de gestão também foram abertos a 375 px com
fonte ampliada, sem transbordamento horizontal no conteúdo.

## Limites

Os dois testes pulados dependem do PDF Lorena, ausente do pacote recebido.
Não foram executados os BAT no Windows nem a instalação em Python 3.14. O
instalador continua exigindo Python 3.12 de 64 bits.

Os cenários rotulados são sintéticos. Não há gabarito completo revisado de uma
prancha real que permita publicar precisão de campo; o acervo não é tratado como
gabarito. O motor e seus limiares não foram ajustados nesta entrega.

Áreas são retângulos normalizados e usam o centro da ocorrência como critério.
Não há detecção automática de legenda ou edição por polígono. Reabrir exclusões
antigas exige revisão explícita depois de remover a área correspondente.

Backups são locais e a restauração não mescla bases. O bloqueio de requisições
protege a consistência neste processo; tarefas com progresso e uso multiusuário
não fazem parte desta entrega. O acervo e as limitações de DWG/XREF/símbolos
explodidos continuam conforme a versão anterior.
