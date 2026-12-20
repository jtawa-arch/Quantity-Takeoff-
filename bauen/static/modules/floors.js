import { $, state, esc, disciplines, disciplineName, floorName } from './context.js';
import {register,useActions} from './registry.js';
const {api,modal,renderFiles,renderSummary,renderTitle,report,toast}=useActions(["api", "modal", "renderFiles", "renderSummary", "renderTitle", "report", "toast"]);
export function initialize(){
register({askFloor,moveToFloor});
const files=$('files'),menu=$('floorMenu');
// Fields to choose a floor: the usual ones, those of the project, or a new name and its position.
function fields(options,chosen){
 const list=selected=>options.map(name=>`<option${name===selected?' selected':''}>${esc(name)}</option>`).join('');
 return `<label>Pavimento<select id="floorName"><option value="">Sem pavimento</option>${list(chosen)}<option value="*">Outro…</option></select></label><div id="floorOther" hidden><label>Nome do pavimento<input id="floorNew" maxlength="60" placeholder="Ex.: Casa de máquinas"></label><label>Exibir depois de<select id="floorAfter"><option value="">Nenhum, é o primeiro</option>${list(options.at(-1))}</select></label></div>`;
}
function bindFields(){
 $('floorName').onchange=()=>{const other=$('floorName').value==='*';$('floorOther').hidden=!other;$('floorNew').required=other;if(other)$('floorNew').focus();};
}
const choice=()=>$('floorName').value==='*'?{pavimento:$('floorNew').value,depois_de:$('floorAfter').value}:{pavimento:$('floorName').value};

// Asked before an import. Resolves with the floor (and the discipline when there is a choice), or null when
// the user gives up. Enter accepts the suggestions.
async function askFloor(file){
 const {options,suggestion,disciplines:folders=[],discipline=''}=await api(`/projects/${state.project}/floors?file=${encodeURIComponent(file)}`);
 const many=folders.length>1,folder=many?`<label>Disciplina<select id="fileDiscipline">${['',...folders].map(name=>`<option value="${esc(name)}"${name===discipline?' selected':''}>${esc(disciplineName(name))}</option>`).join('')}</select></label>`:'';
 return new Promise(resolve=>{
  modal('Importar planta',`<p><b>${esc(file)}</b></p>${folder}${fields(options,suggestion)}<p class="muted">${suggestion?'Pavimento lido do nome do arquivo. Corrija se for outro.':'O nome do arquivo não indica o pavimento.'}</p>`,async()=>resolve({...(many?{disciplina:$('fileDiscipline').value}:{}),...choice()}),'Importar');
  bindFields();$(suggestion?'dialogSubmit':'floorName').focus();$('dialog').addEventListener('close',()=>resolve(null),{once:true});
 });
}
// Floor and folder of a plant. Only what differs is sent; only the lists change, the open plant stays as it is.
async function moveToFloor(id,place){
 const file=state.files.find(f=>f.id===id);if(!file)return;
 const change=Object.fromEntries(Object.entries(place).filter(([key,value])=>key==='depois_de'?value!==undefined:(file[key]||'')!==value));
 if(change.depois_de!==undefined)change.pavimento=place.pavimento;
 if(!Object.keys(change).length)return;
 let moved;
 try{moved=await api(`/files/${id}`,{method:'PATCH',body:JSON.stringify({version:file.version,...change})});}
 finally{
  state.files=await api(`/projects/${state.project}/files`);state.file=state.files.find(f=>f.id===state.file?.id)||null;
  renderFiles();renderTitle();await renderSummary();
 }
 toast(`${moved.name}: ${['disciplina' in change&&'pasta '+disciplineName(moved.disciplina),'pavimento' in change&&floorName(moved.pavimento)].filter(Boolean).join(', ')}.`);
}

// Menu of a plant: one click for the floors already in the project, a form for the others, and its folder.
files.addEventListener('click',e=>{
 const trigger=e.target.closest('[popovertarget="floorMenu"]');if(!trigger)return;
 if(menu.trigger!==trigger&&menu.matches(':popover-open'))menu.hidePopover();
 const file=state.files.find(f=>f.id===trigger.closest('[data-plant]').dataset.plant),current=file.pavimento||'';
 menu.trigger=trigger;
 menu.innerHTML=`<p class="menu-label">Pavimento da planta</p>${[...new Set([...state.files.map(f=>f.pavimento||'').filter(Boolean),''])].map(name=>`<button type="button" data-floor="${esc(name)}" aria-pressed="${name===current}">${esc(floorName(name))}</button>`).join('')}<button type="button" id="floorOtherBtn">Outro pavimento…</button>`
  +`<p class="menu-label">Disciplina da planta</p>${[...new Set([...disciplines(),...state.files.map(f=>f.disciplina||'').filter(Boolean),''])].map(name=>`<button type="button" data-discipline="${esc(name)}" aria-pressed="${name===(file.disciplina||'')}">${esc(disciplineName(name))}</button>`).join('')}`;
 menu.querySelectorAll('[data-floor]').forEach(button=>button.onclick=()=>moveToFloor(file.id,{pavimento:button.dataset.floor}).catch(report));
 menu.querySelectorAll('[data-discipline]').forEach(button=>button.onclick=()=>moveToFloor(file.id,{disciplina:button.dataset.discipline}).catch(report));
 $('floorOtherBtn').onclick=async()=>{
  try{
   const {options}=await api(`/projects/${state.project}/floors`);
   modal('Pavimento da planta',`<p><b>${esc(file.name)}</b></p>${fields(options,current)}`,()=>moveToFloor(file.id,choice()));bindFields();
  }catch(error){report(error);}
 };
});

// Dragging does the same as the menu: on a floor, the plant takes its floor and folder; on a folder, its folder.
let dragged=null;
const group=e=>dragged&&(e.target.closest('.floor')||e.target.closest('.discipline'));
const place=group=>({disciplina:group.closest('.discipline').dataset.discipline,...(group.matches('.floor')?{pavimento:group.dataset.floor}:{})});
const target=group=>{for(const other of files.querySelectorAll('.floor,.discipline'))other.classList.toggle('over',other===group);};
files.addEventListener('dragstart',e=>{dragged=e.target.closest?.('[data-plant]')?.dataset.plant;if(!dragged)return;e.dataTransfer.effectAllowed='move';e.dataTransfer.setData('text/plain',dragged);});
files.addEventListener('dragover',e=>{const over=group(e);if(!over)return;e.preventDefault();e.dataTransfer.dropEffect='move';target(over);});
files.addEventListener('dragleave',e=>{if(!files.contains(e.relatedTarget))target(null);});
files.addEventListener('drop',e=>{const over=group(e);if(!over)return;e.preventDefault();moveToFloor(dragged,place(over)).catch(report);});
files.addEventListener('dragend',()=>{dragged=null;target(null);});

}
