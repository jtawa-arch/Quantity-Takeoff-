import {actions} from './registry.js';
const taskRequest=(...args)=>actions.taskRequest(...args);
import { $, state, ns, statusNames, esc, icon, quickActions } from './context.js';
import {register,useActions} from './registry.js';
const {activeCategory,api,currentSearchRegion,loadFile,modal,mode,openCadReview,openSymbolText,renderCatalog,renderMarkers,renderRows,requestRailDrawing,run,setFocus,setRailActive,toast,zoom}=useActions(["activeCategory", "api", "currentSearchRegion", "loadFile", "modal", "mode", "openCadReview", "openSymbolText", "renderCatalog", "renderMarkers", "renderRows", "requestRailDrawing", "run", "setFocus", "setRailActive", "toast", "zoom"]);
export function initialize(){
register({openAutomatic,openPilot,openSymbolLibrary,pilotRows,runPdfAutomatic,savePilotLabel,startPilotLabel});
function pilotRows(status){const items=status.items||[];return items.length?`<table><thead><tr><th>Equipamento</th><th class="num">Corretos</th><th class="num">Erros</th><th class="num">Plantas</th></tr></thead><tbody>${items.map(row=>`<tr><td>${esc(row.discipline)} · ${esc(row.name)}</td><td class="num">${row.positives}</td><td class="num">${row.negatives}</td><td class="num">${row.files}</td></tr>`).join('')}</tbody></table>`:'<p class="muted">Nenhum exemplo salvo ainda.</p>';}
async function openPilot(){const file=state.file,cat=activeCategory();if(!file){toast('Importe um PDF antes de iniciar o piloto.');return;}if(file.kind!=='pdf'||file.status!=='ready'){toast('O piloto de visão usa PDF pronto. Para DXF, a leitura por bloco é a referência mais precisa.');return;}if(!cat){toast('Selecione o equipamento que deseja ensinar.');return;}const status=await api(`/projects/${state.project}/pilot`),current=(status.items||[]).find(row=>row.id===cat.id)?.positives||0;modal('Piloto de aprendizado BAUEN',`<p>Este piloto não altera o quantitativo nem treina um modelo oculto. Ele cria uma base auditável com exemplos reais para medir se vale evoluir a IA.</p><p><strong>${esc(cat.name)}</strong>: registre exemplos corretos e casos que nunca devem entrar na contagem. Meta inicial: <strong>50 corretos por item</strong>; faltam ${Math.max(0,status.target_per_item-current)}.</p><div class="pilot-actions"><button type="button" class="primary" id="pilotPositive">${icon('plus')}Exemplo correto</button><button type="button" id="pilotNegative">${icon('minus')}Falso positivo / legenda</button><button type="button" id="pilotExport">${icon('download')}Exportar base</button></div><h3>Base atual · ${status.total} exemplos</h3>${pilotRows(status)}<p class="muted">Após escolher um tipo, arraste um retângulo justo sobre cada símbolo. Esc encerra o modo. Use plantas já conferidas; não use dados inventados.</p>`);$('pilotPositive').onclick=()=>startPilotLabel('positive',cat);$('pilotNegative').onclick=()=>startPilotLabel('negative',cat);$('pilotExport').onclick=()=>{const link=document.createElement('a');link.href=`/api/v1/projects/${state.project}/pilot/export.zip`;link.download='BAUEN-piloto-ia.zip';link.click();};}
function startPilotLabel(label,cat){$('dialog').close();state.pilotJob={label,category_id:cat.id};mode('pilot');$('viewerCaption').textContent=`Piloto IA: arraste em volta de ${label==='positive'?'um equipamento correto':'uma legenda/falso positivo'} de ${cat.name}. Esc encerra.`;toast('Desenhe um retângulo justo. O modo permanece ativo para registrar vários exemplos.');}
async function savePilotLabel(box){const job=state.pilotJob;if(!job)return;await run(async()=>{await api(`/files/${state.file.id}/pilot-labels`,{method:'POST',body:JSON.stringify({page:state.page,category_id:job.category_id,label:job.label,box})});toast(`Exemplo ${job.label==='positive'?'correto':'negativo'} salvo. Continue marcando ou pressione Esc.`);},'Salvando exemplo do piloto…');}
async function openAutomatic(options={}){
 const file=state.file,cat=activeCategory();
 if(!file){toast('Importe uma planta antes de quantificar.');return;}
 if(!cat){toast('Selecione o equipamento que deseja levantar.');return;}
 if(file.status!=='ready'){toast('Vincule o DXF antes de quantificar este DWG.');return;}
 if(file.kind==='pdf'){
  if(!options.symbolsOnly&&/^TEL-(RJ45|00[1-6])$/.test(cat.id))return openSymbolText();
  modal('Buscar símbolos iguais',`<label>Equipamento<select id="autoCategory">${state.catalog.map(c=>`<option value="${esc(c.id)}" ${c.id===cat.id?'selected':''}>${esc(c.discipline)} · ${esc(c.name)}</option>`).join('')}</select></label><p>Selecione uma amostra de um único símbolo na planta. Os semelhantes encontrados ficam disponíveis para conferência.</p><label class="checkline"><input id="saveSymbol" type="checkbox" checked> Guardar amostra na biblioteca</label><button type="button" id="autoSymbolText">Buscar família TM1/TM2 com símbolo + texto</button><details class="advanced-settings"><summary>Ajustar a busca</summary><label>Sensibilidade <input id="autoScore" type="range" min="65" max="99" value="86"><output id="autoScoreValue">86%</output></label><label class="checkline"><input id="autoVisibleRegion" type="checkbox"> Buscar apenas na área visível</label><p class="muted">Por padrão, pesquisa a página inteira respeitando as áreas excluídas. Use Ferramentas → Áreas excluídas para retirar legenda e carimbo. O motor vetorial compara linhas e curvas em qualquer rotação e escala entre 80% e 125%. Recorte apenas o símbolo, sem textos ou vizinhos. Ajuste a sensibilidade se faltarem pontos ou aparecerem falsos positivos.</p></details>`,async()=>{const chosen=state.catalog.find(c=>c.id===$('autoCategory').value);renderCatalog(chosen.id);state.pdfAuto={category_id:chosen.id,min_score:Number($('autoScore').value)/100,region:$('autoVisibleRegion').checked?currentSearchRegion():null,save_template:$('saveSymbol').checked};mode('template');$('viewerCaption').textContent='Arraste uma amostra de '+chosen.name+'. Esc cancela.';toast('Desenhe um retângulo justo em volta de um único símbolo.');},'Escolher amostra');
  $('autoSymbolText').onclick=()=>{ $('dialog').close();openSymbolText(); };
  $('autoScore').oninput=()=>{$('autoScoreValue').textContent=$('autoScore').value+'%';};return;
 }
 const sources=await api(`/files/${file.id}/auto-sources`);
 if(!sources.length){toast('Não encontrei blocos CAD neste arquivo.');return;}
 return openCadReview(file,cat,sources);
}

$('autoBtn').onclick=()=>run(openAutomatic,'Preparando a contagem automática…');
async function openSymbolLibrary(){
 setRailActive('railSymbols');
 if(!state.project){requestRailDrawing('Biblioteca de símbolos',true);return;}
 const templates=await api(`/projects/${state.project}/templates`);
 if(!templates.length){
  modal('Biblioteca de símbolos do projeto',`<div class="library-empty"><h3>Nenhum símbolo ensinado neste projeto</h3><p>Escolha um equipamento e selecione uma amostra na planta PDF para guardar seu primeiro símbolo.</p><button type="button" id="teachFirstSymbol" class="primary">Ensinar primeiro símbolo</button><button type="button" id="libraryReferences">Ver 32 referências</button></div>`);
  $('teachFirstSymbol').onclick=()=>{$('dialog').close();if(state.file?.kind==='pdf'&&state.file.status==='ready'){setFocus(false);run(openAutomatic,'Preparando amostra…');}else requestRailDrawing('Ensinar um símbolo',true);};
  $('libraryReferences').onclick=()=>$('referencesBtn').click();
  return;
 }
 if(state.file?.kind!=='pdf'||state.file.status!=='ready'){requestRailDrawing('Aplicar símbolos da biblioteca',true);return;}

 modal('Biblioteca de símbolos do projeto',`<p><b>${templates.length} amostra(s) ensinada(s)</b> de diferentes equipamentos. Aplique várias amostras à página atual: <b>${esc(state.file.name)}</b>, página ${state.page+1}. Você pode criar quantos equipamentos precisar no catálogo; cada variação pode ter outra amostra.</p><div class="source-list">${templates.map((t,i)=>`<label><input type="checkbox" data-symbol-template="${i}" checked><b>${esc(t.discipline)} · ${esc(t.category_name)}</b><small>${esc(t.file_name)} · pág. ${t.page+1} <button type="button" data-delete-template="${i}" title="Apagar amostra">Excluir amostra</button></small></label>`).join('')}</div><p class="muted">Combina caminhos vetoriais e reconhecimento visual das amostras, inclusive entre arquivos PDF. Símbolos com desenhos diferentes precisam ser ensinados novamente. Todos os candidatos desta busca ficarão pendentes para revisão, inclusive os da própria amostra. Até 60 amostras por execução para proteger o desempenho.</p>`,async()=>{
  const ids=[...document.querySelectorAll('[data-symbol-template]:checked')].map(el=>templates[Number(el.dataset.symbolTemplate)].id);
  if(!ids.length)throw Error('Selecione pelo menos uma amostra.');
  const fileId=state.file.id,project=state.project;const res=await taskRequest(`/projects/${project}/templates/run`,{file_id:fileId,page:state.page,template_ids:ids},'Buscando símbolos da biblioteca');if(state.file?.id!==fileId){toast('Busca concluída na planta de origem.');return;}
  await loadFile();$('statusFilter').value='all';$('search').value='';$('layerFilter').value='';renderRows();renderMarkers();
  toast(`Biblioteca: ${res.processed} modelo(s), ${res.found} NOVO(S) candidato(s) pendentes. Revise antes de confirmar.`);
  $('viewerCaption').textContent=`Busca de ${res.processed} símbolo(s): ${res.found} novos candidatos para conferência.`;
 },'Aplicar símbolos selecionados');
 $('dialogContent').querySelectorAll('[data-delete-template]').forEach(b=>b.onclick=async e=>{
  e.preventDefault();e.stopPropagation();
  const item=templates[Number(b.dataset.deleteTemplate)];
  if(!confirm(`Excluir a amostra de ${item.category_name}? As contagens já feitas serão preservadas.`))return;
  try{await api(`/projects/${state.project}/templates/${item.id}`,{method:'DELETE'});$('dialog').close();$('symbolsBtn').click();}catch(e){toast(e.message);}
 });
}
$('symbolsBtn').onclick=()=>run(openSymbolLibrary,'Preparando biblioteca de símbolos…');
$('pilotBtn').onclick=()=>run(openPilot,'Abrindo o piloto de aprendizado…');
async function runPdfAutomatic(box){
 const job=state.pdfAuto;if(!job)return;state.pdfAuto=null;mode('pan');$('viewerCaption').textContent='Roda do mouse: zoom · Arraste: navegação · Quantificar: selecione a amostra ou o bloco';
 const fileId=state.file.id;try{const result=await taskRequest(`/files/${fileId}/auto-count-pdf`,{page:state.page,category_id:job.category_id,template:box,min_score:job.min_score,region:job.region,save_template:job.save_template},'Buscando símbolos iguais');if(state.file?.id!==fileId){toast('Busca concluída na planta de origem.');return;}await loadFile();if(result.found){$('statusFilter').value='all';$('layerFilter').value='';$('search').value='';renderRows();renderMarkers();}const cat=state.catalog.find(item=>item.id===job.category_id);const info=result.diagnostics?` (vetor: ${result.diagnostics.vector}; imagem: ${result.diagnostics.raster}; combinados: ${result.diagnostics.both})`:'';const message=result.found?`${result.found} NOVO(S) candidato(s) por ${result.method||'análise'}${info}: ${result.confirmed} confirmado(s), ${result.pending} para revisão. ${result.existing_retained||0} marcação(ões) anterior(es) mantida(s).`:(result.existing_retained?`Nenhum candidato novo. ${result.existing_retained} marcação(ões) anterior(es) mantida(s). Tente selecionar outro exemplar do mesmo símbolo.`:'Nenhum símbolo semelhante detectado. Selecione somente os traços do símbolo, evitando tubulações e textos.');
const warnings=result.diagnostics?.warnings||[];
const outcome=message+(warnings.length?' '+warnings.join(' '):'');
$('viewerCaption').textContent=outcome;toast(outcome);}catch(error){toast(error.message);}
}

}
