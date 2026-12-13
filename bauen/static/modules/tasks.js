import {$,state,icon} from './context.js';
import {register,useActions} from './registry.js';
const {api,toast}=useActions(['api','toast']);
let active=null,polling=false;
const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms));

export function initialize(){
 const panel=document.createElement('aside');panel.id='taskPanel';panel.className='task-panel';panel.hidden=true;
 panel.setAttribute('aria-label','Análise em segundo plano');
 panel.innerHTML='<div><b id="taskTitle">Analisando a planta</b><button id="taskDismiss" class="icon-btn" type="button" hidden aria-label="Fechar resultado">'+icon('x')+'</button></div><progress id="taskProgress" max="100" value="0" aria-label="Progresso da análise"></progress><span id="taskStage" role="status" aria-live="polite"></span><small>Você pode navegar e ampliar a planta.</small><div><button id="taskResult" type="button" hidden>Ver resultado</button><button id="taskCancel" type="button">Cancelar análise</button><button id="taskRetry" type="button" hidden>Reconectar</button></div>';
 document.querySelector('.canvas-workbench').append(panel);
 $('taskDismiss').onclick=()=>{if(active)return;panel.hidden=true;sessionStorage.removeItem('bauen-q-task');};
 $('taskCancel').onclick=async()=>{if(!active)return;try{await api('/tasks/'+active.id,{method:'DELETE'});$('taskCancel').disabled=true;$('taskStage').textContent='Aguardando cancelamento na próxima etapa…';}catch(error){toast(error.message);}};
 $('taskRetry').onclick=()=>resume();
 register({taskRequest});
 window.addEventListener('beforeunload',e=>{if(active){e.preventDefault();e.returnValue='';}});
 // The server keeps running jobs during a browser reload. Never resubmit them.
 if(sessionStorage.getItem('bauen-q-task'))resume();
}

function paint(job){
 $('taskPanel').hidden=false;$('taskProgress').value=job.progress;
 $('taskStage').textContent=job.stage;$('taskCancel').disabled=false;
 $('taskCancel').hidden=!['queued','running'].includes(job.status);
 $('taskDismiss').hidden=['queued','running'].includes(job.status);
 $('taskRetry').hidden=true;
}

async function poll(job){
 while(true){
  job=await api('/tasks/'+job.id);paint(job);
  if(!['queued','running'].includes(job.status))return job;
  await delay(650);
 }
}

function resultButton(result,path,context){
 $('taskResult').hidden=!(path.endsWith('/symbol-text/preview')||path.endsWith('/quality/evaluate'));
 $('taskResult').onclick=()=>{
  window.dispatchEvent(new CustomEvent(path.endsWith('/quality/evaluate')?'bauen-quality-result':'bauen-symbol-text-result',{detail:{result,context}}));
 };
}

async function finish(job,path,context){
 if(job.status==='cancelled')throw Error('Análise cancelada antes da gravação.');
 if(job.status==='failed')throw Error(job.result?.error||'Falha na análise.');
 resultButton(job.result,path,context);
 return job.result;
}

export async function taskRequest(path,body,label='Analisando a planta…'){
 if(active)throw Error('Já há uma análise nesta aba. Acompanhe o progresso ou cancele.');
 const context={file:state.file?.id,page:state.page,project:state.project};
 const job=await api('/tasks',{method:'POST',body:JSON.stringify({path,body})});
 active={id:job.id,path,context};sessionStorage.setItem('bauen-q-task',JSON.stringify(active));
 polling=true;
 $('taskTitle').textContent=label;$('taskResult').hidden=true;paint(job);
 if($('dialog').open)$('dialog').close();
 let terminal=false;
 try{const ended=await poll(job);terminal=true;return await finish(ended,path,context);}
 catch(error){$('taskStage').textContent=error.message;$('taskRetry').hidden=terminal;throw error;}
 finally{polling=false;if(terminal)active=null;}
}

async function resume(){
 let saved;try{saved=JSON.parse(sessionStorage.getItem('bauen-q-task'));}catch{return;}
 if(!saved||polling)return;
 polling=true;
 active=saved;$('taskPanel').hidden=false;$('taskStage').textContent='Recuperando análise…';
 try{
  const result=await finish(await poll(saved),saved.path,saved.context);
  $('taskStage').textContent='Análise concluída. O resultado foi recuperado.';
  resultButton(result,saved.path,saved.context);toast('Análise recuperada. Confira o resultado.');
 }catch(error){$('taskStage').textContent=error.message;$('taskDismiss').hidden=false;$('taskRetry').hidden=false;}
 finally{active=null;polling=false;}
}
