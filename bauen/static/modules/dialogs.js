import { $, state, esc } from './context.js';
import {register} from './registry.js';
export function initialize(){
register({api,modal,projectOptions,report,run,toast});
let toastTimer,dialogAction,dialogGeneration=0;
function toast(message){$('toast').textContent=message;$('toast').classList.toggle('visible',!!message);clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('toast').classList.remove('visible'),5500);}
// A background task writes its own error in the task panel.
function report(error){if(!error.shown)toast(error.message);}
async function api(path,options={}){const r=await fetch('/api/v1'+path,{...options,headers:{'X-Bauen-Client':'1',...(options.body instanceof FormData?{}:{'Content-Type':'application/json'}),...options.headers}});let body;try{body=await r.json();}catch{throw Error('Resposta inválida. Confira se o servidor continua aberto.');}if(!r.ok)throw Object.assign(Error(body.error||'Falha na operação.'),{status:r.status,data:body});return body;}
async function run(action,label='Processando…'){if(state.busy)return;state.busy=true;$('busyText').textContent=label;$('busy').hidden=false;try{await action();}catch(e){report(e);}finally{state.busy=false;$('busy').hidden=true;}}
function modal(title,html,action,submit='Salvar'){dialogGeneration++;$('dialogSubmit').disabled=false;$('dialogTitle').textContent=title;$('dialogContent').innerHTML=html;dialogAction=action;$('dialogSubmit').hidden=!action;$('dialogSubmit').textContent=submit;$('dialog').showModal();}
// A field with a problem inside a closed section would block the form without showing why.
$('dialogForm').addEventListener('invalid',e=>{const section=e.target.closest('details');if(section)section.open=true;},true);
$('closeDialog').onclick=$('cancelDialog').onclick=()=>$('dialog').close();
$('dialogForm').onsubmit=async e=>{e.preventDefault();if(!dialogAction)return;const button=$('dialogSubmit');const label=button.textContent,generation=dialogGeneration;button.disabled=true;button.textContent='Processando…';try{await dialogAction();if(generation===dialogGeneration)$('dialog').close();}catch(err){report(err);}finally{if(generation===dialogGeneration){button.disabled=false;button.textContent=label;}}};
function projectOptions(){$('projectSelect').innerHTML=state.projects.length?state.projects.map(p=>`<option value="${p.id}">${esc(p.name)}</option>`).join(''):'<option value="">Crie um projeto</option>';$('projectSelect').value=state.project||'';$('projectTitle').textContent=state.projects.find(p=>p.id===state.project)?.name||'Novo levantamento';window.dispatchEvent(new Event('bauen-project-change'));}

}
