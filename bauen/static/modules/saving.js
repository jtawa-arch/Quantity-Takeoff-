import { $, state, esc, count } from './context.js';
import {register,useActions} from './registry.js';
const {api,awaitManualWrites,modal,run,toast}=useActions(["api", "awaitManualWrites", "modal", "run", "toast"]);
export function initialize(){
register({chooseBak,finishSurvey,keepFile});
// Files saved where the person chooses (item 34): the backup .bak on Ctrl+S and, on Finalizar,
// the spreadsheet and the .bak together. The browser's save window opens right after the key or
// the click, as it requires; without it (another browser), the files go to the Downloads folder.
const BAK={description:'Backup do levantamento',accept:{'application/octet-stream':['.bak']}};
const two=n=>String(n).padStart(2,'0');
// The same name the server gives: "Projeto 2026-12-28 14h30.bak".
function bakName(name){
 const d=new Date(),clean=(name||'').replace(/[^\p{L}\p{N}_\- ]+/gu,'').trim().slice(0,80)||'projeto';
 return `${clean} ${d.getFullYear()}-${two(d.getMonth()+1)}-${two(d.getDate())} ${two(d.getHours())}h${two(d.getMinutes())}.bak`;
}
// Asks where to save the .bak. null: no save window here, the file goes to Downloads; false: cancelled.
async function chooseBak(){
 const name=bakName(state.projects.find(p=>p.id===state.project)?.name);
 if(!window.showSaveFilePicker)return {name,handle:null};
 try{return {name,handle:await window.showSaveFilePicker({suggestedName:name,types:[BAK],id:'bauen-backup'})};}
 catch(error){if(error.name==='AbortError')return false;throw error;}
}
async function download(url){
 const r=await fetch(url);
 if(!r.ok)throw Error((await r.json().catch(()=>null))?.error||'Não deu para gerar o arquivo. Confira se o servidor continua aberto.');
 return r.blob();
}
async function write(handle,blob){const out=await handle.createWritable();await out.write(blob);await out.close();}
function toDownloads(blob,name){
 const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=name;document.body.append(a);a.click();a.remove();
 setTimeout(()=>URL.revokeObjectURL(a.href),60000);
}
const bakUrl=()=>`/api/v1/projects/${encodeURIComponent(state.project)}/export?como=bak`;
// Writes the .bak chosen by chooseBak. Returns where it went, for the message.
async function keepFile(choice){
 const blob=await download(bakUrl());
 if(choice.handle){await write(choice.handle,blob);return choice.handle.name;}
 toDownloads(blob,choice.name);return `${choice.name}, na pasta Downloads`;
}

async function finishSurvey(){
 if(!state.project){toast('Crie um projeto primeiro.');return;}
 await run(async()=>{
  await awaitManualWrites();
  const info=await api(`/projects/${state.project}/finalize`),project=state.project;
  const pending=info.pendentes?`<p class="finish-warning"><span class="badge warning">Atenção</span> Ainda ${info.pendentes===1?'há 1 ponto':`há ${info.pendentes.toLocaleString('pt-BR')} pontos`} para revisar. A planilha traz só os confirmados.</p>`:'';
  modal('Finalizar levantamento',`<p><b>${esc(info.nome)}</b><br>${count(info.plantas,'planta','plantas')} · ${count(info.confirmadas,'ponto confirmado','pontos confirmados')}</p>${pending}<p>Escolha a pasta. A planilha e o backup do levantamento são salvos juntos, com o mesmo nome:</p><p class="finish-files"><code>${esc(info.arquivo)}.xlsx</code><code>${esc(info.arquivo)}.bak</code></p><p class="muted">Para reabrir o levantamento depois, use Gerenciar plantas e projetos › Projetos › Importar projeto, com o arquivo .bak.</p>`,async()=>{
   // The folder window first: the browser only opens it right after the click.
   let folder=null;
   if(window.showDirectoryPicker){
    try{folder=await window.showDirectoryPicker({id:'bauen-finalizar',mode:'readwrite',startIn:'documents'});}
    catch(error){if(error.name==='AbortError')throw Error('Nenhuma pasta escolhida. Nada foi salvo.');throw error;}
   }
   const [xlsx,bak]=await Promise.all([download(`/api/v1/projects/${encodeURIComponent(project)}/export.xlsx`),download(bakUrl())]);
   if(folder){
    for(const [blob,ext] of [[xlsx,'.xlsx'],[bak,'.bak']])await write(await folder.getFileHandle(info.arquivo+ext,{create:true}),blob);
   }else{toDownloads(xlsx,info.arquivo+'.xlsx');toDownloads(bak,info.arquivo+'.bak');}
   await api(`/projects/${project}/finalize`,{method:'POST',body:'{}'});
   toast(`Levantamento finalizado. A planilha e o backup .bak foram salvos ${folder?`na pasta ${folder.name}`:'na pasta Downloads'}.`);
  },info.pendentes?'Finalizar assim mesmo':'Escolher a pasta e salvar');
 },'Conferindo o levantamento…');
}
$('finishBtn').onclick=finishSurvey;
}
