import { $, state, esc, count } from './context.js';
import {register,useActions} from './registry.js';
const {api,awaitManualWrites,modal,run,toast}=useActions(["api", "awaitManualWrites", "modal", "run", "toast"]);
export function initialize(){
register({chooseBak,finishSurvey,keepFile});
// Files saved where the person chooses (item 34): the backup .bak on Ctrl+S and, on Finalizar,
// the spreadsheet and the .bak, one Save as window after the other, in the same folder. The browser's save window opens right after the key or
// the click, as it requires; without it (another browser), the files go to the Downloads folder.
const BAK={description:'Backup do levantamento',accept:{'application/octet-stream':['.bak']}};
const XLSX={description:'Planilha do Excel',accept:{'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet':['.xlsx']}};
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
  modal('Finalizar levantamento',`<p><b>${esc(info.nome)}</b><br>${count(info.plantas,'planta','plantas')} · ${count(info.confirmadas,'ponto confirmado','pontos confirmados')}</p>${pending}<p>Ao clicar em <b>Salvar</b>, a janela Salvar como do Windows abre duas vezes, na mesma pasta: primeiro para a planilha, depois para o backup do levantamento. Os dois saem com o mesmo nome:</p><p class="finish-files"><code>${esc(info.arquivo)}.xlsx</code><code>${esc(info.arquivo)}.bak</code></p><p class="muted">Para reabrir o levantamento depois, use Gerenciar plantas e projetos › Projetos › Importar projeto, com o arquivo .bak.</p>`,async()=>{
   const files=()=>Promise.all([download(`/api/v1/projects/${encodeURIComponent(project)}/export.xlsx`),download(bakUrl())]);
   const done=async names=>{
    await api(`/projects/${project}/finalize`,{method:'POST',body:'{}'});
    toast(`Levantamento finalizado. Salvos: ${names}.`);
   };
   if(!window.showSaveFilePicker){
    const [xlsx,bak]=await files();toDownloads(xlsx,info.arquivo+'.xlsx');toDownloads(bak,info.arquivo+'.bak');
    return done(`${info.arquivo}.xlsx e ${info.arquivo}.bak, na pasta Downloads`);
   }
   // The Save as window, not a folder window: it accepts any place, the Desktop too. It opens right after
   // the click, as the browser requires; the second one starts in the folder chosen for the first (same id).
   const ask=(ext,type)=>window.showSaveFilePicker({suggestedName:info.arquivo+ext,types:[type],id:'bauen-finalizar',startIn:'documents'});
   let sheet;
   try{sheet=await ask('.xlsx',XLSX);}
   catch(error){if(error.name==='AbortError')throw Error('Nada foi salvo. Clique em Salvar para escolher onde.');throw error;}
   const [xlsx,bak]=await files();
   await write(sheet,xlsx);
   let backup=null;
   try{backup=await ask('.bak',BAK);}
   catch(error){if(!['AbortError','SecurityError','NotAllowedError'].includes(error.name))throw error;}
   if(backup){await write(backup,bak);return done(`${sheet.name} e ${backup.name}`);}
   // Some browsers want a new click for the second window, and the person may have closed it.
   modal('Finalizar levantamento',`<p>Planilha salva: <b>${esc(sheet.name)}</b>.</p><p>Falta o backup do levantamento. Clique em <b>Salvar backup</b> e salve o arquivo .bak, de preferência na mesma pasta da planilha.</p>`,async()=>{
    let handle;
    try{handle=await ask('.bak',BAK);}
    catch(error){if(error.name==='AbortError')throw Error('O backup .bak não foi salvo. Clique em Salvar backup para escolher onde.');throw error;}
    await write(handle,bak);await done(`${sheet.name} e ${handle.name}`);
   },'Salvar backup');
  },info.pendentes?'Salvar assim mesmo':'Salvar');
 },'Conferindo o levantamento…');
}
$('finishBtn').onclick=finishSurvey;
}
