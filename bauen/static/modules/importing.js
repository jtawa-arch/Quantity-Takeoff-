import { $, state, esc, count, disciplineName } from './context.js';
import {register,useActions} from './registry.js';
const {api,askFloor,awaitManualWrites,confirmTipo,loadFile,modal,rememberView,renderFiles,report,run,setSidebarCollapsed,toast}=useActions(["api", "askFloor", "awaitManualWrites", "confirmTipo", "loadFile", "modal", "rememberView", "renderFiles", "report", "run", "setSidebarCollapsed", "toast"]);
export function initialize(){
register({importFiles});
// Plants come from the file window, one or several, from a whole folder, or dropped on the window. One plant
// asks its floor as always; several are checked in one list and then imported one after the other.
const PLANT=/\.(pdf|dxf|dwg)$/i,MOST=100,LOOKED=1000;
const order=new Intl.Collator('pt-BR',{numeric:true,sensitivity:'base'});
const folderOf=path=>path.includes('/')?path.slice(0,path.lastIndexOf('/')):'';
const closed=()=>new Promise(resolve=>$('dialog').addEventListener('close',resolve,{once:true}));
const send=(file,fields)=>{const fd=new FormData();fd.append('file',file);for(const [key,value] of Object.entries(fields))fd.append(key,value);return api(`/projects/${state.project}/files`,{method:'POST',body:fd});};

// Files as they came, each with the folder it was in: other files are left out, and the plants go folder
// by folder, a folder's before its subfolders', with the numbers in their names in order (PV2 before PV10).
async function importFiles(list){
 if(!list.length||state.busy)return;
 if(!state.project){toast('Crie um projeto para importar as plantas.');$('newProject').click();return;}
 const items=list.map(item=>item.file?item:{file:item,path:item.webkitRelativePath||item.name});
 const plants=items.filter(item=>PLANT.test(item.file.name)).sort((a,b)=>order.compare(folderOf(a.path),folderOf(b.path))||order.compare(a.file.name,b.file.name)),ignored=items.filter(item=>!PLANT.test(item.file.name));
 if(!plants.length){toast('Nenhuma planta entre os arquivos: só entram PDF, DXF e DWG.');return;}
 if(plants.length>MOST){toast(`São ${plants.length} plantas: importe até ${MOST} de cada vez.`);return;}
 if(plants.length===1&&!ignored.length)return importOne(plants[0].file);
 return reviewMany(plants,ignored);
}

// One plant: its floor is asked, it is imported and opened, and a title that says it is a typical floor is
// confirmed once it is open.
async function importOne(file){
 let floor;try{floor=await askFloor(file.name);}catch(error){report(error);}
 if(!floor)return;
 let r;
 await run(async()=>{await awaitManualWrites();rememberView();r=await send(file,floor);state.files=await api(`/projects/${state.project}/files`);state.file=state.files.find(f=>f.id===r.id);state.page=0;renderFiles();await loadFile();if(state.file?.status==='ready'&&innerWidth<=1200)setSidebarCollapsed(true);toast(r.status==='awaiting_conversion'?'DWG preservado. Vincule o DXF para continuar.':'Planta importada. Confira as informações do arquivo.');},'Importando e preparando a planta…');
 if(r?.pavimento_tipo)confirmTipo(r.id,r.pavimento_tipo).catch(report);
}

// Several plants: one list with the floor and, when there is a choice, the discipline read from each name,
// to correct before importing. A plant whose name the project already has starts unticked.
async function reviewMany(plants,ignored){
 const answer=await api(`/projects/${state.project}/floors?${plants.map(item=>'file='+encodeURIComponent(item.file.name)).join('&')}`);
 const read=answer.files||[{suggestion:answer.suggestion,discipline:answer.discipline}],folders=answer.disciplines||[],many=folders.length>1;
 const rows=plants.map((item,i)=>({...item,floor:read[i].suggestion,discipline:read[i].discipline,known:state.files.some(f=>f.name.toLowerCase()===item.file.name.toLowerCase())}));
 const floors=chosen=>`<option value="">Sem pavimento</option>${answer.options.map(name=>`<option${name===chosen?' selected':''}>${esc(name)}</option>`).join('')}<option value="*">Outro…</option>`;
 const disciplines=chosen=>['',...folders].map(name=>`<option value="${esc(name)}"${name===chosen?' selected':''}>${esc(disciplineName(name))}</option>`).join('');
 const row=(r,i)=>`<tr data-row="${i}"><td class="import-pick"><input type="checkbox" aria-label="Importar ${esc(r.file.name)}"${r.known?'':' checked'}></td>`
  +`<td><b>${esc(r.file.name)}</b><small>${[folderOf(r.path)&&esc(folderOf(r.path)),r.known&&'Já está no projeto',!r.floor&&'O nome não indica o pavimento'].filter(Boolean).join(' · ')}</small></td>`
  +(many?`<td><select class="import-discipline" aria-label="Disciplina de ${esc(r.file.name)}">${disciplines(r.discipline)}</select></td>`:'')
  +`<td><select class="import-floor" aria-label="Pavimento de ${esc(r.file.name)}">${floors(r.floor)}</select><input class="import-new" maxlength="60" placeholder="Nome do pavimento" aria-label="Nome do pavimento novo de ${esc(r.file.name)}" hidden></td></tr>`;
 const left=ignored.length?`<p class="muted">${ignored.length===1?'1 arquivo ficou de fora':`${ignored.length} arquivos ficaram de fora`}: só entram PDF, DXF e DWG (${esc(ignored.slice(0,3).map(item=>item.file.name).join(', '))}${ignored.length>3?'…':''}).</p>`:'';
 let chosen=null;
 modal(`Importar ${count(rows.length,'planta','plantas')}`,`<p class="muted">O pavimento${many?' e a disciplina':''} de cada planta ${many?'vêm':'vem'} do nome do arquivo. Corrija o que for outro e desmarque o que não for importar.</p>${left}`
  +`<div class="import-table"><table><thead><tr><th class="import-pick"><input type="checkbox" id="importAll" aria-label="Marcar todas"></th><th>Planta</th>${many?'<th>Disciplina</th>':''}<th>Pavimento</th></tr></thead><tbody>${rows.map(row).join('')}</tbody></table></div>`
  +'<p class="muted">Um pavimento com nome novo entra no fim da lista do prédio; depois, mude a posição pelo menu ⋯ da planta.</p>',
  ()=>{chosen=picked();},'Importar');
 const box=$('dialogContent'),line=i=>box.querySelector(`[data-row="${i}"]`),ticks=()=>[...box.querySelectorAll('tbody .import-pick input')];
 // The button says how many go in; the box in the header ticks or unticks them all. Outro… asks the name
 // of the new floor, needed only for a plant that goes in.
 const sync=()=>{
  for(const tr of box.querySelectorAll('tbody tr')){const other=tr.querySelector('.import-floor').value==='*',name=tr.querySelector('.import-new');name.hidden=!other;name.required=other&&tr.querySelector('.import-pick input').checked;}
  const on=ticks().filter(tick=>tick.checked).length,all=$('importAll');all.checked=on===rows.length;all.indeterminate=on>0&&on<rows.length;
  $('dialogSubmit').disabled=!on;$('dialogSubmit').textContent=on?`Importar ${count(on,'planta','plantas')}`:'Importar';
 };
 box.querySelector('tbody').onchange=e=>{sync();if(e.target.matches('.import-floor')&&e.target.value==='*')e.target.nextElementSibling.focus();};
 $('importAll').onchange=()=>{for(const tick of ticks())tick.checked=$('importAll').checked;sync();};
 const picked=()=>rows.flatMap((r,i)=>{
  const tr=line(i);if(!tr.querySelector('.import-pick input').checked)return [];
  const floor=tr.querySelector('.import-floor'),other=floor.value==='*';
  return [{...r,other,fields:{pavimento:other?tr.querySelector('.import-new').value:floor.value,...(many?{disciplina:tr.querySelector('.import-discipline').value}:{})}}];
 });
 sync();$('dialogSubmit').focus();
 await closed();
 if(chosen?.length)await importMany(chosen);
}

// One after the other, as the server takes them. The plants show up in the list as they come in; at the end
// the one at the top of the list opens (the server sends them in the order of the floors) and, on a wide
// screen, the list stays open to check the floors. Parar lets the one on its way finish. A floor with a new
// name goes in last, so that it takes the end of the building. What did not come in is listed with the
// reason. Then each plant whose title says it is a typical floor is confirmed, one at a time.
async function importMany(chosen){
 const rows=[...chosen.filter(r=>!r.other),...chosen.filter(r=>r.other)];
 const done=[],failed=[],skipped=[],stop=$('busyStop');let stopping=false;
 stop.disabled=false;stop.hidden=false;
 stop.onclick=()=>{stopping=true;stop.disabled=true;$('busyText').textContent='Parando depois desta planta…';};
 try{
  await run(async()=>{
   await awaitManualWrites();rememberView();
   for(const [i,r] of rows.entries()){
    if(stopping){skipped.push(r);continue;}
    $('busyText').textContent=`Importando ${i+1} de ${rows.length}: ${r.file.name}`;
    try{done.push(await send(r.file,r.fields));}catch(error){failed.push([r,error.message]);continue;}
    state.files=await api(`/projects/${state.project}/files`);renderFiles();
   }
   const ids=new Set(done.map(r=>r.id)),first=state.files.filter(f=>ids.has(f.id)).sort((a,b)=>(!a.disciplina)-(!b.disciplina)||(a.disciplina||'').localeCompare(b.disciplina||'','pt-BR'))[0];
   if(first){state.file=first;state.page=0;renderFiles();await loadFile();if(innerWidth>1200)setSidebarCollapsed(false);}
  },'Importando plantas…');
 }finally{stop.hidden=true;stop.onclick=null;}
 const waiting=done.filter(r=>r.status==='awaiting_conversion').length,dwg=waiting?` ${waiting===1?'1 DWG espera':`${waiting} DWG esperam`} o DXF convertido: abra para vincular.`:'';
 if(failed.length||skipped.length){
  modal('Importar plantas',`<p><b>${count(done.length,'planta importada','plantas importadas')} de ${rows.length}.</b>${dwg}</p>`
   +(failed.length?`<p>Não entraram:</p><ul class="import-failed">${failed.map(([r,why])=>`<li><b>${esc(r.file.name)}</b>: ${esc(why)}</li>`).join('')}</ul>`:'')
   +(skipped.length?`<p>${skipped.length===1?'Ficou de fora 1 planta':`Ficaram de fora ${skipped.length} plantas`}, porque a importação foi parada: ${esc(skipped.map(r=>r.file.name).join(', '))}.</p>`:''),null);
  await closed();
 }else if(done.length)toast(`${count(done.length,'planta importada','plantas importadas')}. Confira o pavimento ${done.length===1?'dela':'de cada uma'} na lista.${dwg}`);
 for(const r of done){
  if(!r.pavimento_tipo)continue;
  try{await confirmTipo(r.id,r.pavimento_tipo);}catch(error){report(error);continue;}
  if($('dialog').open)await closed();
 }
}

const pick=list=>[...list].map(file=>({file,path:file.webkitRelativePath||file.name}));
for(const id of ['fileInput','folderInput'])$(id).onchange=e=>{const list=pick(e.target.files);e.target.value='';importFiles(list).catch(report);};
$('folderBtn').onclick=$('emptyFolder').onclick=()=>{if(!state.project){$('newProject').click();return;}$('folderInput').click();};

// Dropped on the window: files, or folders with everything inside them. A plant dragged inside the plant list
// carries no file and is left to the list.
// The notice goes away when the files leave the window, and also when the dragging stops some other way
// (Esc): while files are over the window, dragover keeps coming.
const dragsFiles=e=>[...(e.dataTransfer?.types||[])].includes('Files');
const blocked=()=>state.busy||$('dialog').open;
let away;
const zone=on=>{$('dropZone').hidden=!on;clearTimeout(away);if(on)away=setTimeout(()=>zone(false),400);};
addEventListener('dragover',e=>{if(!dragsFiles(e))return;e.preventDefault();e.dataTransfer.dropEffect=blocked()?'none':'copy';zone(!blocked());});
addEventListener('dragleave',e=>{if(dragsFiles(e)&&!e.relatedTarget)zone(false);});
addEventListener('drop',e=>{
 if(!dragsFiles(e))return;
 e.preventDefault();zone(false);if(blocked())return;
 dropped(e.dataTransfer).then(list=>list.length>LOOKED?toast(`São mais de ${LOOKED} arquivos: solte uma pasta menor, com até ${MOST} plantas.`):importFiles(list)).catch(report);
});
// The entries are taken while the drop lasts; the folders are read afterwards, down to their last file, or
// until there are more files than the import looks at.
function dropped(data){
 const entries=[...data.items].filter(item=>item.kind==='file').map(item=>item.webkitGetAsEntry?.()).filter(Boolean),files=[...data.files];
 if(!entries.length)return Promise.resolve(pick(files));
 const out=[];
 const read=entry=>new Promise((resolve,reject)=>entry.file(resolve,reject));
 const walk=async(entry,path)=>{
  if(out.length>LOOKED)return;
  if(entry.isFile){out.push({file:await read(entry),path:path+entry.name});return;}
  if(!entry.isDirectory)return;
  const reader=entry.createReader();
  for(let batch;out.length<=LOOKED&&(batch=await new Promise((resolve,reject)=>reader.readEntries(resolve,reject))).length;)for(const child of batch)await walk(child,path+entry.name+'/');
 };
 return entries.reduce((chain,entry)=>chain.then(()=>walk(entry,'')),Promise.resolve()).then(()=>out);
}

}
