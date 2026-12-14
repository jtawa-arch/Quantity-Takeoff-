import { $, state, esc, icon, count, settings, equipmentName, equipmentOptions } from './context.js';
import {register,useActions} from './registry.js';
const {activeCategory,api,currentSearchRegion,loadFile,loadPage,modal,mode,openCadReview,openSymbolText,renderCatalog,renderMarkers,renderRows,report,requestRailDrawing,run,setFocus,setRailActive,setReviewCollapsed,showReviewTab,taskDone,taskRequest,toast}=useActions(["activeCategory", "api", "currentSearchRegion", "loadFile", "loadPage", "modal", "mode", "openCadReview", "openSymbolText", "renderCatalog", "renderMarkers", "renderRows", "report", "requestRailDrawing", "run", "setFocus", "setRailActive", "setReviewCollapsed", "showReviewTab", "taskDone", "taskRequest", "toast"]);
export function initialize(){
register({openAutomatic,openPilot,openSymbolLibrary,pilotRows,reviewPending,runPdfAutomatic,savePilotLabel,saveSettings,searchFields,searchFinished,searchValues,startPilotLabel});
function pilotRows(status){const items=status.items||[];return items.length?`<table><thead><tr><th>Equipamento</th><th class="num">Corretos</th><th class="num">Erros</th><th class="num">Plantas</th></tr></thead><tbody>${items.map(row=>`<tr><td>${esc(equipmentName(row))}</td><td class="num">${row.positives}</td><td class="num">${row.negatives}</td><td class="num">${row.files}</td></tr>`).join('')}</tbody></table>`:'<p class="muted">Nenhum exemplo salvo ainda.</p>';}
async function openPilot(){const file=state.file,cat=activeCategory();if(!file){toast('Importe um PDF antes de iniciar o piloto.');return;}if(file.kind!=='pdf'||file.status!=='ready'){toast('O piloto de visão usa PDF pronto. Para DXF, a leitura por bloco é a referência mais precisa.');return;}if(!cat){toast('Selecione o equipamento que deseja ensinar.');return;}const status=await api(`/projects/${state.project}/pilot`),current=(status.items||[]).find(row=>row.id===cat.id)?.positives||0;modal('Piloto de aprendizado BAUEN',`<p>Este piloto não altera o quantitativo nem treina um modelo oculto. Ele cria uma base auditável com exemplos reais para medir se vale evoluir a IA.</p><p><strong>${esc(cat.name)}</strong>: registre exemplos corretos e casos que nunca devem entrar na contagem. Meta inicial: <strong>50 corretos por item</strong>; faltam ${Math.max(0,status.target_per_item-current)}.</p><div class="pilot-actions"><button type="button" class="primary" id="pilotPositive">${icon('plus')}Exemplo correto</button><button type="button" id="pilotNegative">${icon('minus')}Falso positivo / legenda</button><button type="button" id="pilotExport">${icon('download')}Exportar base</button></div><h3>Base atual · ${status.total} exemplos</h3>${pilotRows(status)}<p class="muted">Após escolher um tipo, arraste um retângulo justo sobre cada símbolo. Esc encerra o modo. Use plantas já conferidas; não use dados inventados.</p>`);$('pilotPositive').onclick=()=>startPilotLabel('positive',cat);$('pilotNegative').onclick=()=>startPilotLabel('negative',cat);$('pilotExport').onclick=()=>{const link=document.createElement('a');link.href=`/api/v1/projects/${state.project}/pilot/export.zip`;link.download='BAUEN-piloto-ia.zip';link.click();};}
function startPilotLabel(label,cat){$('dialog').close();state.pilotJob={label,category_id:cat.id};mode('pilot');$('viewerCaption').textContent=`Piloto IA: arraste em volta de ${label==='positive'?'um equipamento correto':'uma legenda/falso positivo'} de ${cat.name}. Esc encerra.`;toast('Desenhe um retângulo justo. O modo permanece ativo para registrar vários exemplos.');}
async function savePilotLabel(box){const job=state.pilotJob;if(!job)return;await run(async()=>{await api(`/files/${state.file.id}/pilot-labels`,{method:'POST',body:JSON.stringify({page:state.page,category_id:job.category_id,label:job.label,box})});toast(`Exemplo ${job.label==='positive'?'correto':'negativo'} salvo. Continue marcando ou pressione Esc.`);},'Salvando exemplo do piloto…');}
// Sensitivity and threshold are saved with the project only when they change.
async function saveSettings(values){
 const project=state.projects.find(p=>p.id===state.project),now=settings();
 if(!project||Object.entries(values).every(([key,value])=>now[key]===value))return;
 project.settings=await api(`/projects/${project.id}/settings`,{method:'PATCH',body:JSON.stringify(values)});
}
// Options shared by the PDF and the CAD search.
function searchFields(){
 const value=Math.round(settings().sensitivity*100);
 return {
  label:'<label class="checkline"><input id="autoWithText" type="checkbox"> Símbolo + texto: a etiqueta ao lado (TM1, DF-012…) confirma ou desempata</label>',
  sensitivity:`<label>Sensibilidade: <output id="autoScoreValue">${value}%</output><input id="autoScore" type="range" min="65" max="99" value="${value}"></label><p class="muted">Fica guardada neste projeto. Aumente se aparecerem símbolos parecidos; reduza se faltarem iguais.</p>`
 };
}
async function searchValues(){
 const min_score=Number($('autoScore').value)/100,with_text=$('autoWithText').checked;
 await saveSettings({sensitivity:min_score});
 return {min_score,with_text};
}
$('dialogContent').addEventListener('input',e=>{if(e.target.id==='autoScore')$('autoScoreValue').textContent=e.target.value+'%';});

async function openAutomatic(options={}){
 const file=state.file,cat=activeCategory();
 if(!file){toast('Importe uma planta antes de quantificar.');return;}
 if(!cat){toast('Selecione o equipamento que deseja levantar.');return;}
 if(file.status!=='ready'){toast('Vincule o DXF antes de quantificar este DWG.');return;}
 if(file.kind!=='pdf')return openCadReview(file,cat);
 if(!options.symbolsOnly&&/^TEL-(RJ45|00[1-6])$/.test(cat.id))return openSymbolText();
 const fields=searchFields();
 modal('Buscar símbolos iguais',`<label>Equipamento<select id="autoCategory">${equipmentOptions(cat.id)}</select></label><label>Onde buscar<select id="autoArea"><option value="page">Prancha inteira</option><option value="view">Só a área visível agora</option><option value="draw">Uma região que vou desenhar</option></select></label>${fields.label}<label class="checkline"><input id="saveSymbol" type="checkbox" checked> Guardar amostra na biblioteca</label><details class="advanced-settings"><summary>Ajustar a busca</summary>${fields.sensitivity}<button type="button" id="autoSymbolText">Buscar pela etiqueta ao lado do símbolo (TM1, TM2…)</button></details><p class="muted">Na planta, arraste um retângulo em volta de um único símbolo, sem texto nem tubulação. Tudo o que for encontrado entra como pendente.</p>`,async()=>{
  const chosen=state.catalog.find(c=>c.id===$('autoCategory').value),area=$('autoArea').value;
  const job={category_id:chosen.id,area,region:area==='view'?currentSearchRegion():null,save_template:$('saveSymbol').checked,...await searchValues()};
  renderCatalog(chosen.id);state.pdfAuto=job;mode('template');
  $('viewerCaption').textContent='Arraste uma amostra de '+chosen.name+'. Esc cancela.';
  toast('Desenhe um retângulo justo em volta de um único símbolo.');
 },'Escolher amostra');
 $('autoSymbolText').onclick=()=>{$('dialog').close();openSymbolText();};
}

$('autoBtn').onclick=()=>run(openAutomatic,'Preparando a contagem automática…');
async function openSymbolLibrary(){
 setRailActive('railSymbols');
 if(!state.project){requestRailDrawing('Biblioteca de símbolos',true);return;}
 const templates=await api(`/projects/${state.project}/templates`);
 if(!templates.length){
  modal('Biblioteca de símbolos do projeto',`<div class="library-empty"><h3>Nenhum símbolo ensinado neste projeto</h3><p>Escolha um equipamento e selecione uma amostra na planta PDF para guardar seu primeiro símbolo.</p><button type="button" id="teachFirstSymbol" class="primary">Ensinar primeiro símbolo</button><button type="button" id="libraryReferences">Ver ${esc($('referencesBtn').querySelector('.badge')?.textContent)} referências</button></div>`);
  $('teachFirstSymbol').onclick=()=>{$('dialog').close();if(state.file?.kind==='pdf'&&state.file.status==='ready'){setFocus(false);run(openAutomatic,'Preparando amostra…');}else requestRailDrawing('Ensinar um símbolo',true);};
  $('libraryReferences').onclick=()=>$('referencesBtn').click();
  return;
 }
 if(state.file?.kind!=='pdf'||state.file.status!=='ready'){requestRailDrawing('Aplicar símbolos da biblioteca',true);return;}

 modal('Biblioteca de símbolos do projeto',`<p><b>${count(templates.length,'amostra guardada','amostras guardadas')}</b>. Escolha quais aplicar em <b>${esc(state.file.name)}</b>, página ${state.page+1}.</p><div class="source-list">${templates.map((t,i)=>`<label><input type="checkbox" data-symbol-template="${i}" checked><b>${esc(equipmentName({discipline:t.discipline,name:t.category_name}))}</b><small>${esc(t.file_name)} · pág. ${t.page+1}${t.origin==='legenda'?' · lido da legenda':''} <button type="button" data-delete-template="${i}" title="Apagar amostra">Excluir amostra</button></small></label>`).join('')}</div><p class="muted">Símbolos com desenhos diferentes precisam de uma amostra cada. Tudo o que for encontrado entra como pendente. Até 60 amostras por vez.</p>`,async()=>{
  const ids=[...document.querySelectorAll('[data-symbol-template]:checked')].map(el=>templates[Number(el.dataset.symbolTemplate)].id);
  if(!ids.length)throw Error('Selecione pelo menos uma amostra.');
  await taskRequest(`/projects/${state.project}/templates/run`,{file_id:state.file.id,page:state.page,template_ids:ids},'Buscando símbolos da biblioteca');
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
const clip=box=>{
 const x=Math.max(0,box.x),y=Math.max(0,box.y);
 return {x,y,width:Math.min(1,box.x+box.width)-x,height:Math.min(1,box.y+box.height)-y};
};
async function runPdfAutomatic(box){
 const job=state.pdfAuto;if(!job)return;
 if(job.area==='draw'&&!job.template){
  job.template=clip(box);$('viewerCaption').textContent='Agora arraste a região onde buscar. Esc cancela.';
  toast('Amostra escolhida. Arraste a região da planta onde a busca deve acontecer.');return;
 }
 state.pdfAuto=null;mode('pan');
 const body={page:state.page,category_id:job.category_id,template:job.template||clip(box),region:job.template?clip(box):job.region,
  min_score:job.min_score,with_text:job.with_text,save_template:job.save_template};
 try{await taskRequest(`/files/${state.file.id}/auto-count-pdf`,body,'Buscando símbolos iguais');}catch(error){report(error);}
}

// Short account of a search: how many, how long, what was kept and what needs attention.
function searchMessage(result){
 const info=result.diagnostics,parts=[];
 const kept=result.existing_retained?count(result.existing_retained,'já estava marcado e continua como estava.','já estavam marcados e continuam como estavam.'):'';
 if(result.found)parts.push(`${count(result.found,'símbolo novo','símbolos novos')} em ${info.seconds.toLocaleString('pt-BR')} s, por ${result.method}. Entram como pendentes.`,kept);
 else if(kept)parts.push('Nenhum símbolo novo.',kept);
 else parts.push('Nenhum símbolo igual encontrado. Enquadre só os traços do símbolo, sem texto nem tubulação, ou reduza a sensibilidade.');
 if(info.label)parts.push(`Etiqueta ${info.label.expected}: ${count(info.label.matched,'confere','conferem')}, ${count(info.label.conflict,'divergente','divergentes')} e ${info.label.missing} sem etiqueta.`);
 if(info.excluded_zones)parts.push(count(info.excluded_zones,'achado ficou fora, em área excluída.','achados ficaram fora, em áreas excluídas.'));
 return [...parts,...info.warnings].filter(Boolean).join(' ');
}
function libraryMessage(result){
 const found=result.found?`${count(result.found,'símbolo novo','símbolos novos')}. Entram como pendentes.`:'Nenhum símbolo novo.';
 const names=result.skipped.map(s=>state.catalog.find(c=>c.id===s.category_id)?.name||'amostra');
 return `${count(result.processed,'amostra aplicada','amostras aplicadas')}: ${found}`+(names.length?` Sem comparação: ${names.join(', ')}. Escolha outra amostra para ${names.length===1?'esse símbolo':'esses símbolos'}.`:'');
}
// Same ending for a search followed on screen or recovered after a page reload.
async function searchFinished(result,context){
 const here=state.file?.id===context.file;
 if(here)await loadFile();
 const message=result.diagnostics?searchMessage(result):libraryMessage(result);
 taskDone(here?message:message+' Abra a planta de origem para conferir.',here&&result.found?()=>reviewPending(context.page):null);
}
function reviewPending(page=state.page){
 if(page!==state.page){state.page=page;$('pageSelect').value=page;loadPage();}
 $('statusFilter').value='pending';$('layerFilter').value='';$('search').value='';
 setFocus(false);setReviewCollapsed(false);showReviewTab(false);renderRows();renderMarkers();
}

}
