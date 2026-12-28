import { $, state, equipmentOptions, refused } from './context.js';
import {register,useActions} from './registry.js';
const {activeCategory,api,category,changeMarks,chooseBak,keepFile,loadPage,mode,renderMarkers,renderRows,renderSummary,run,toast,visibleMarks,zoom}=useActions(["activeCategory", "api", "category", "changeMarks", "chooseBak", "keepFile", "loadPage", "mode", "renderMarkers", "renderRows", "renderSummary", "run", "toast", "visibleMarks", "zoom"]);
export function initialize(){
register({hasManualWrites,awaitManualWrites,enqueue,historyFor,queueManualPoint,recordEdit,removePoint,replayEdit,saveProject,syncManualUI});
let queue=Promise.resolve(),pending=0,manualPending=0,manualSaveFailed=false;
// Changes to the marks are saved in order, one request at a time. The screen does not wait for them;
// whoever opens another sheet, undoes or saves the project does.
function enqueue(write){
 pending++;$('saveStatus').textContent='Salvando…';syncManualUI();
 const done=queue.then(write).finally(()=>{
  pending--;if(!pending)$('saveStatus').textContent=manualSaveFailed?'Confira: houve ponto não salvo':'Tudo salvo';
  syncManualUI();
 });
 queue=done.catch(()=>{});
 return done;
}
const editHistory=new Map();
function historyFor(file=state.file?.id){if(!editHistory.has(file))editHistory.set(file,{undo:[],redo:[]});return editHistory.get(file);}
function recordEdit(file,entry){const h=historyFor(file);h.undo.push(entry);h.redo=[];}
function syncManualUI(){
 const cat=activeCategory(),ready=state.file?.status==='ready',manual=state.mode==='count';
 $('manualBar').hidden=!manual||!ready;
 $('manualCategory').innerHTML=equipmentOptions(cat?.id);
 const total=state.marks.filter(m=>m.page===state.page&&m.source==='manual'&&m.category_id===cat?.id&&m.status!=='rejected').length;
 $('manualCount').textContent=manualPending?`${manualPending} ponto(s) salvando…`:`${total} ponto(s) manuais · clique para adicionar`;
 const history=historyFor();$('undoManual').disabled=!history.undo.length&&!pending;$('redoManual').disabled=!history.redo.length||pending>0;
 if(manual&&ready)$('viewerCaption').textContent='Clique: adicionar ponto · Arraste: mover planta · Roda: zoom · Ctrl+Z / Ctrl+Y: desfazer / refazer · Ctrl+S: salvar';
 else if(state.mode==='erase')$('viewerCaption').textContent='Clique em uma marcação para excluí-la da contagem · Arraste para navegar · Esc: concluir';
 else if(state.mode==='pan')$('viewerCaption').textContent='Arraste para navegar · Roda do mouse para ampliar · C para marcar manualmente';
}
function queueManualPoint(p){
 const job={file:state.file.id,page:state.page,x:p.x/state.baseW,y:p.y/state.baseH,category_id:$('category').value,status:$('manualStatus').value};
 if(job.x<0||job.y<0||job.x>1||job.y>1){toast('Clique dentro da folha da planta.');return;}
 if(!job.category_id){toast('Selecione um equipamento.');return;}
 manualPending++;
 enqueue(async()=>{
  try{
   const m=await api(`/files/${job.file}/marks`,{method:'POST',body:JSON.stringify(job)});
   recordEdit(job.file,{label:'marcação manual',items:[{id:m.id,page:job.page,before:{status:'rejected'},after:{status:m.status}}]});
   if(state.file?.id===job.file){
    if(!state.marks.some(old=>old.id===m.id))state.marks.push({...m,attrs:typeof m.attrs==='string'?JSON.parse(m.attrs):m.attrs});
    $('showMarks').checked=true;$('statusFilter').value='all';$('layerFilter').value='';$('search').value='';
    renderRows();renderMarkers();await renderSummary();
   }
   learn(m);
  }catch(error){
   // The symbol already has this point (or the spot is excluded): nothing was lost, it is only said.
   if(error.status===409)toast(error.message);
   else{manualSaveFailed=true;toast('Ponto não salvo: '+error.message);}
  }
  finally{manualPending--;}
 });
}
// The drawing under a manual point becomes a sample, so the next survey finds the same drawing
// by itself. It runs beside the queue: the points keep saving while the drawing is read.
// Only good news is shown; a point on a plain wall or a known drawing teaches nothing, quietly.
function learn(m){
 api(`/marks/${m.id}/amostra`,{method:'POST',body:'{}'}).then(r=>{
  if(r.guardada){
   const name=state.catalog.find(c=>c.id===m.category_id)?.name||'o equipamento';
   toast(`Desenho novo guardado para ${name}: o próximo levantamento procura os iguais.`);
  }else if(r.outro){
   toast(r.motivo);
  }
 }).catch(()=>{});
}
async function removePoint(id){
 await run(async()=>{await changeMarks([id],{status:'rejected'});toast('Ponto excluído da contagem. O histórico foi mantido.');},'Excluindo ponto…');
}
async function replayEdit(direction){
 await run(async()=>{
  await queue;
  const file=state.file?.id,h=historyFor(file),source=h[direction],entry=source.at(-1);
  if(!entry){toast(direction==='undo'?'Nada para desfazer nesta planta.':'Nada para refazer nesta planta.');return;}
  const undo=direction==='undo';
  const changes=entry.items.map(item=>{
   const current=state.marks.find(m=>m.id===item.id);
   if(!current)throw Error('Marcação não encontrada. Reabra a planta.');
   return {id:item.id,version:current.version,expected:undo?item.after:item.before,values:undo?item.before:item.after};
  });
  const result=await api(`/files/${file}/restore-marks`,{method:'POST',body:JSON.stringify({changes})});
  source.pop();h[undo?'redo':'undo'].push(entry);
  for(const m of result.marks){const index=state.marks.findIndex(old=>old.id===m.id);if(index>=0)state.marks[index]=m;}
  state.selected=new Set(entry.items.map(m=>m.id));
  const page=entry.items[0].page;
  if(state.page!==page){state.page=page;$('pageSelect').value=page;loadPage();}
  // The list keeps its filter, unless it would hide what has just changed.
  const listed=new Set(visibleMarks().map(m=>m.id));
  if(entry.items.some(item=>!listed.has(item.id))){$('statusFilter').value=state.marks.some(m=>state.selected.has(m.id)&&refused(m))?'rejected':'all';$('search').value='';$('layerFilter').value='';}
  $('showMarks').checked=true;
  renderRows();renderMarkers();await renderSummary();$('saveStatus').textContent='Tudo salvo';
  toast((undo?'Desfeito: ':'Refeito: ')+entry.label+'.');
 },direction==='undo'?'Desfazendo…':'Refazendo…');
}
$('undoManual').onclick=()=>replayEdit('undo');
$('redoManual').onclick=()=>replayEdit('redo');
// Ctrl+S: the changes are already saved one by one; it records the moment and saves the backup .bak
// of the project where the person chooses (item 34). The save window comes first, while the key still counts.
async function saveProject(){
 if($('dialog').open||$('commandDialog').open){toast('Conclua ou feche o formulário antes de salvar o projeto.');return;}
 if(state.busy){toast('Aguarde a operação atual terminar.');return;}
 if(!state.project){toast('Crie ou abra um projeto primeiro.');return;}
 const choice=await chooseBak().catch(error=>{toast(error.message);return false;});
 await run(async()=>{
  await queue;
  if(manualSaveFailed)throw Error('Houve ponto não salvo. Confira a planta antes de continuar.');
  const saved=await api(`/projects/${state.project}/save`,{method:'POST'});
  const time=new Date(saved.saved_at).toLocaleTimeString('pt-BR',{hour:'2-digit',minute:'2-digit'});
  $('saveStatus').textContent='Salvo às '+time;
  if(!choice){toast(`Projeto salvo às ${time}. O backup .bak não foi salvo.`);return;}
  toast(`Projeto salvo às ${time}. Backup salvo: ${await keepFile(choice)}.`);
 },choice?'Salvando projeto e backup…':'Salvando projeto…');
}

function hasManualWrites(){return pending>0;}
function awaitManualWrites(){return queue;}

}
