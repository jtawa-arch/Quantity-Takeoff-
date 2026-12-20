import { $, state, esc, count, percent, settings, equipmentName, equipmentOptions } from './context.js';
import {register,useActions} from './registry.js';
const {activeCategory,api,currentSearchRegion,loadFile,loadPage,modal,mode,openCadReview,renderCatalog,renderMarkers,renderRows,report,requestPlant,run,setFocus,setReviewCollapsed,showReviewTab,taskDone,taskRequest,toast}=useActions(["activeCategory", "api", "currentSearchRegion", "loadFile", "loadPage", "modal", "mode", "openCadReview", "renderCatalog", "renderMarkers", "renderRows", "report", "requestPlant", "run", "setFocus", "setReviewCollapsed", "showReviewTab", "taskDone", "taskRequest", "toast"]);
export function initialize(){
register({openAutomatic,openSymbolLibrary,reviewPending,runPdfAutomatic,saveSettings,searchFields,searchFinished});
// Sensitivity and threshold are saved with the project only when they change.
async function saveSettings(values){
 const project=state.projects.find(p=>p.id===state.project),now=settings();
 if(!project||Object.entries(values).every(([key,value])=>now[key]===value))return;
 project.settings=await api(`/projects/${project.id}/settings`,{method:'PATCH',body:JSON.stringify(values)});
}
// Shared by the PDF and the CAD search. The sensitivity is the one of the project: the server reads it from there.
function searchFields(){
 return `<label class="checkline"><input id="autoWithText" type="checkbox"> Símbolo + texto: a etiqueta ao lado (TM1, DF-012…) confirma ou desempata</label><p class="muted">Sensibilidade de ${percent(settings().sensitivity)}%. Para mudar, use Ferramentas → Precisão.</p>`;
}

async function openAutomatic(){
 const file=state.file,cat=activeCategory();
 if(!file){requestPlant();return;}
 if(!cat){toast('Selecione o equipamento que deseja levantar.');return;}
 if(file.status!=='ready'){requestPlant();return;}
 if(file.kind!=='pdf')return openCadReview(file,cat);
 modal('Buscar iguais',`<label>Equipamento<select id="autoCategory">${equipmentOptions(cat.id)}</select></label><label>Onde buscar<select id="autoArea"><option value="page">Planta inteira</option><option value="view">Só a área visível agora</option><option value="draw">Uma região que vou desenhar</option></select></label>${searchFields()}<label class="checkline"><input id="saveSymbol" type="checkbox" checked> Guardar amostra em Meus símbolos</label><p class="muted">Na planta, arraste um retângulo em volta de um único símbolo, sem texto nem tubulação. Tudo o que for encontrado entra como pendente.</p>`,async()=>{
  const chosen=state.catalog.find(c=>c.id===$('autoCategory').value),area=$('autoArea').value;
  const job={category_id:chosen.id,area,region:area==='view'?currentSearchRegion():null,save_template:$('saveSymbol').checked,with_text:$('autoWithText').checked};
  renderCatalog(chosen.id);state.pdfAuto=job;mode('template');
  $('viewerCaption').textContent='Arraste uma amostra de '+chosen.name+'. Esc cancela.';
  toast('Desenhe um retângulo justo em volta de um único símbolo.');
 },'Escolher amostra');
}

$('autoBtn').onclick=()=>run(openAutomatic,'Preparando a contagem automática…');
async function openSymbolLibrary(){
 if(!state.project){requestPlant(true);return;}
 const templates=await api(`/projects/${state.project}/templates`);
 if(!templates.length){
  modal('Meus símbolos','<p>Nenhum símbolo guardado neste projeto.</p><p>O <b>Levantamento automático</b> guarda aqui os símbolos que lê na legenda. <b>Buscar iguais</b> guarda a amostra que você desenhar na planta.</p>');
  return;
 }
 if(state.file?.kind!=='pdf'||state.file.status!=='ready'){requestPlant(true);return;}
 modal('Meus símbolos',`<p><b>${count(templates.length,'amostra guardada','amostras guardadas')}</b>. Escolha quais aplicar em <b>${esc(state.file.name)}</b>, página ${state.page+1}.</p><div class="source-list">${templates.map((t,i)=>`<label><input type="checkbox" data-symbol-template="${i}" checked><b>${esc(equipmentName({discipline:t.discipline,name:t.category_name}))}</b><small>${esc(t.file_name)} · pág. ${t.page+1}${t.origin==='legenda'?' · lido da legenda':t.origin==='marcacao'?' · aprendido da sua marcação':''} <button type="button" data-delete-template="${i}" title="Apagar amostra">Excluir amostra</button></small></label>`).join('')}</div><p class="muted">Símbolos com desenhos diferentes precisam de uma amostra cada. Tudo o que for encontrado entra como pendente. Até 60 amostras por vez.</p>`,async()=>{
  const ids=[...document.querySelectorAll('[data-symbol-template]:checked')].map(el=>templates[Number(el.dataset.symbolTemplate)].id);
  if(!ids.length)throw Error('Selecione pelo menos uma amostra.');
  await taskRequest(`/projects/${state.project}/templates/run`,{file_id:state.file.id,page:state.page,template_ids:ids},'Buscando meus símbolos');
 },'Aplicar símbolos selecionados');
 $('dialogContent').querySelectorAll('[data-delete-template]').forEach(b=>b.onclick=async e=>{
  e.preventDefault();e.stopPropagation();
  const item=templates[Number(b.dataset.deleteTemplate)];
  if(!confirm(`Excluir a amostra de ${item.category_name}? As contagens já feitas serão preservadas.`))return;
  try{await api(`/projects/${state.project}/templates/${item.id}`,{method:'DELETE'});$('dialog').close();$('symbolsBtn').click();}catch(e){toast(e.message);}
 });
}
$('symbolsBtn').onclick=()=>run(openSymbolLibrary,'Abrindo meus símbolos…');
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
  with_text:job.with_text,save_template:job.save_template};
 try{await taskRequest(`/files/${state.file.id}/auto-count-pdf`,body,'Buscando símbolos iguais');}catch(error){report(error);}
}

// Short account of a search: how many, how long, what was kept and what needs attention.
function searchMessage(result){
 const info=result.diagnostics,parts=[];
 const kept=result.existing_retained?count(result.existing_retained,'já estava marcado e continua como estava.','já estavam marcados e continuam como estavam.'):'';
 if(result.found)parts.push(`${count(result.found,'símbolo novo','símbolos novos')} em ${info.seconds.toLocaleString('pt-BR')} s, por ${result.method}. Entram como pendentes.`,kept);
 else if(kept)parts.push('Nenhum símbolo novo.',kept);
 else parts.push('Nenhum símbolo igual encontrado. Enquadre só os traços do símbolo, sem texto nem tubulação, ou reduza a sensibilidade em Ferramentas → Precisão.');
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
