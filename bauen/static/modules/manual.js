import { $, state, ns, statusNames, esc, quickActions } from './context.js';
import {register,useActions} from './registry.js';
const {activeCategory,api,category,changeSelected,loadPage,mode,renderMarkers,renderRows,renderSummary,run,toast,zoom}=useActions(["activeCategory", "api", "category", "changeSelected", "loadPage", "mode", "renderMarkers", "renderRows", "renderSummary", "run", "toast", "zoom"]);
export function initialize(){
register({hasManualWrites,awaitManualWrites,historyFor,queueManualPoint,recordEdit,removePoint,replayEdit,saveProject,syncManualUI});
let manualQueue=Promise.resolve(),manualPending=0,manualSaveFailed=false;
const editHistory=new Map();
function historyFor(file=state.file?.id){if(!editHistory.has(file))editHistory.set(file,{undo:[],redo:[]});return editHistory.get(file);}
function recordEdit(file,entry){const h=historyFor(file);h.undo.push(entry);h.redo=[];}
function syncManualUI(){
 const cat=activeCategory(),ready=state.file?.status==='ready',manual=state.mode==='count';
 $('manualBar').hidden=!manual||!ready;
 const select=$('manualCategory');
 select.innerHTML=state.catalog.map(c=>`<option value="${esc(c.id)}">${esc(c.discipline)} · ${esc(c.name)}</option>`).join('');
 select.value=cat?.id||'';
 const total=state.marks.filter(m=>m.page===state.page&&m.source==='manual'&&m.category_id===cat?.id&&m.status!=='rejected').length;
 $('manualCount').textContent=manualPending?`${manualPending} ponto(s) salvando…`:`${total} ponto(s) manuais · clique para adicionar`;
 const history=historyFor();$('undoManual').disabled=!history.undo.length&&!manualPending;$('redoManual').disabled=!history.redo.length||manualPending>0;
 if(manual&&ready)$('viewerCaption').textContent='Clique: adicionar ponto · Arraste: mover planta · Roda: zoom · Ctrl+Z / Ctrl+Y: desfazer / refazer · Ctrl+S: salvar';
 else if(state.mode==='erase')$('viewerCaption').textContent='Clique em uma marcação para excluí-la da contagem · Arraste para navegar · Esc: concluir';
 else if(state.mode==='pan')$('viewerCaption').textContent='Arraste para navegar · Roda do mouse para ampliar · C para marcar manualmente';
}
function queueManualPoint(p){
 const job={file:state.file.id,page:state.page,x:p.x/state.baseW,y:p.y/state.baseH,category_id:$('category').value,status:$('manualStatus').value};
 if(job.x<0||job.y<0||job.x>1||job.y>1){toast('Clique dentro da folha da planta.');return;}
 if(!job.category_id){toast('Selecione um equipamento.');return;}
 manualPending++;$('saveStatus').textContent='Salvando pontos…';syncManualUI();
 manualQueue=manualQueue.then(async()=>{
  try{
   const m=await api(`/files/${job.file}/marks`,{method:'POST',body:JSON.stringify(job)});
   recordEdit(job.file,{label:'marcação manual',items:[{id:m.id,page:job.page,before:{status:'rejected'},after:{status:m.status}}]});
   if(state.file?.id===job.file){
    if(!state.marks.some(old=>old.id===m.id))state.marks.push({...m,attrs:typeof m.attrs==='string'?JSON.parse(m.attrs):m.attrs});
    $('showMarks').checked=true;$('statusFilter').value='all';$('layerFilter').value='';$('search').value='';
    renderRows();renderMarkers();await renderSummary();
   }
   $('saveStatus').textContent='Tudo salvo';
  }catch(error){manualSaveFailed=true;toast('Ponto não salvo: '+error.message);}
  finally{manualPending--;$('saveStatus').textContent=manualPending?'Salvando pontos…':manualSaveFailed?'Confira: houve ponto não salvo':'Tudo salvo';syncManualUI();}
 });
}
async function removePoint(id){
 await run(async()=>{await manualQueue;state.selected=new Set([id]);await changeSelected({status:'rejected'});state.selected.clear();renderRows();renderMarkers();toast('Ponto excluído da contagem. O histórico foi mantido.');},'Excluindo ponto…');
}
async function replayEdit(direction){
 await run(async()=>{
  await manualQueue;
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
  $('statusFilter').value='all';$('search').value='';$('layerFilter').value='';$('showMarks').checked=true;
  renderRows();renderMarkers();await renderSummary();$('saveStatus').textContent='Tudo salvo';
  toast((undo?'Desfeito: ':'Refeito: ')+entry.label+'.');
 },direction==='undo'?'Desfazendo…':'Refazendo…');
}
$('undoManual').onclick=()=>replayEdit('undo');
$('redoManual').onclick=()=>replayEdit('redo');
async function saveProject(){
 if($('dialog').open||$('commandDialog').open){toast('Conclua ou feche o formulário antes de salvar o projeto.');return;}
 if(state.busy){toast('Aguarde a operação atual terminar.');return;}
 if(!state.project){toast('Crie ou abra um projeto primeiro.');return;}
 await run(async()=>{
  await manualQueue;
  if(manualSaveFailed)throw Error('Houve ponto não salvo. Confira a planta antes de continuar.');
  const saved=await api(`/projects/${state.project}/save`,{method:'POST'});
  const time=new Date(saved.saved_at).toLocaleTimeString('pt-BR',{hour:'2-digit',minute:'2-digit'});
  $('saveStatus').textContent='Salvo às '+time;toast('Projeto salvo às '+time+'.');
 },'Salvando projeto…');
}
$('saveBtn').onclick=saveProject;

function hasManualWrites(){return manualPending>0;}
function awaitManualWrites(){return manualQueue;}

}
