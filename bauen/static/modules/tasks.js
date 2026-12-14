import {$,state,icon,count} from './context.js';
import {register,useActions} from './registry.js';
const {api,renderMarkers,searchFinished,toast}=useActions(['api','renderMarkers','searchFinished','toast']);
const STORED='bauen-q-task',SEARCH=/\/(auto-count-pdf|templates\/run)$/;
let active=null,polling=false;
const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms));

export function initialize(){
 const panel=document.createElement('aside');panel.id='taskPanel';panel.className='task-panel';panel.hidden=true;
 panel.setAttribute('aria-label','Análise em segundo plano');
 panel.innerHTML='<b id="taskTitle">Analisando a planta</b><span id="taskStage" role="status" aria-live="polite"></span><button id="taskResult" type="button" hidden>Ver resultado</button><button id="taskCancel" type="button">Cancelar</button><button id="taskRetry" type="button" hidden>Reconectar</button><button id="taskDismiss" class="icon-btn" type="button" hidden aria-label="Fechar resultado">'+icon('x')+'</button><progress id="taskProgress" max="100" value="0" aria-label="Progresso da análise"></progress>';
 document.querySelector('.canvas-workbench').append(panel);
 $('taskDismiss').onclick=dismiss;
 $('taskCancel').onclick=async()=>{if(!active)return;try{await api('/tasks/'+active.id,{method:'DELETE'});$('taskCancel').disabled=true;$('taskStage').textContent='Cancelando…';}catch(error){toast(error.message);}};
 $('taskRetry').onclick=()=>resume();
 register({taskRequest,taskDone});
 window.addEventListener('beforeunload',e=>{if(active){e.preventDefault();e.returnValue='';}});
 // The server keeps running jobs during a browser reload. Never resubmit them.
 if(sessionStorage.getItem(STORED))resume();
}

function dismiss(){if(active)return;$('taskPanel').hidden=true;sessionStorage.removeItem(STORED);}

function paint(job){
 const running=['queued','running'].includes(job.status),found=state.found?.points.length;
 $('taskPanel').hidden=false;$('taskProgress').hidden=!running;$('taskProgress').value=job.progress;
 $('taskStage').textContent=job.stage+(running&&found?' · '+count(found,'achado até agora','achados até agora'):'');
 $('taskCancel').disabled=job.stage.startsWith('Cancelamento');$('taskCancel').hidden=!running;
 $('taskDismiss').hidden=running;$('taskRetry').hidden=true;
}

// Provisional results appear on the drawing while the search is still running.
function preview(points,context){
 state.found=points&&{...context,points};renderMarkers();
}

async function poll(job,context){
 let seen=0;
 try{
  while(true){
   job=await api(`/tasks/${job.id}?after=${seen}`);
   if(job.partial){seen=job.partial_version;preview(job.partial,context);}
   paint(job);
   if(!['queued','running'].includes(job.status))return job;
   await delay(650);
  }
 }finally{if(state.found)preview(null);}
}

// Final message of a search. It stays in the panel until the user opens the result or closes it.
function taskDone(message,view){
 $('taskPanel').hidden=false;$('taskTitle').textContent='Busca concluída';$('taskStage').textContent=message;
 $('taskResult').hidden=!view;$('taskResult').onclick=()=>{dismiss();view();};
}

function resultButton(result,path,context){
 $('taskResult').hidden=!(path.endsWith('/symbol-text/preview')||path.endsWith('/quality/evaluate'));
 $('taskResult').onclick=()=>{
  window.dispatchEvent(new CustomEvent(path.endsWith('/quality/evaluate')?'bauen-quality-result':'bauen-symbol-text-result',{detail:{result,context}}));
 };
}

async function finish(job,path,context){
 if(job.status==='cancelled')throw Error('Análise cancelada. Nada foi gravado.');
 if(job.status==='failed')throw Error(job.result?.error||'Falha na análise.');
 resultButton(job.result,path,context);
 return job.result;
}

export async function taskRequest(path,body,label='Analisando a planta…'){
 if(active)throw Error('Já há uma análise nesta aba. Acompanhe o progresso ou cancele.');
 const context={file:state.file?.id,page:state.page,project:state.project};
 const job=await api('/tasks',{method:'POST',body:JSON.stringify({path,body})});
 active={id:job.id,path,context,label};sessionStorage.setItem(STORED,JSON.stringify(active));
 polling=true;toast('');
 $('taskTitle').textContent=label;$('taskResult').hidden=true;paint(job);
 if($('dialog').open)$('dialog').close();
 let terminal=false;
 try{const ended=await poll(job,context);terminal=true;const result=await finish(ended,path,context);if(SEARCH.test(path)){active=null;await searchFinished(result,context);}return result;}
 catch(error){$('taskStage').textContent=error.message;$('taskRetry').hidden=terminal;error.shown=true;throw error;}
 finally{polling=false;if(terminal)active=null;}
}

async function resume(){
 let saved;try{saved=JSON.parse(sessionStorage.getItem(STORED));}catch{return;}
 if(!saved||polling)return;
 polling=true;
 active=saved;$('taskPanel').hidden=false;$('taskTitle').textContent=saved.label||'Analisando a planta';$('taskStage').textContent='Recuperando análise…';
 try{
  const result=await finish(await poll(saved,saved.context),saved.path,saved.context);
  active=null;
  if(SEARCH.test(saved.path)){while(state.busy)await delay(100);await searchFinished(result,saved.context);}
  else{$('taskStage').textContent='Análise concluída. O resultado foi recuperado.';resultButton(result,saved.path,saved.context);toast('Análise recuperada. Confira o resultado.');}
 }catch(error){$('taskStage').textContent=error.message;$('taskDismiss').hidden=false;$('taskRetry').hidden=false;}
 finally{active=null;polling=false;}
}
