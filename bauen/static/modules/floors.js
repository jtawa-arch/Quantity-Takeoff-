import { $, state, esc, floorName } from './context.js';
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

// Asked before an import. Resolves with the floor, or null when the user gives up. Enter accepts the suggestion.
async function askFloor(file){
 const {options,suggestion}=await api(`/projects/${state.project}/floors?file=${encodeURIComponent(file)}`);
 return new Promise(resolve=>{
  modal('Importar planta',`<p><b>${esc(file)}</b></p>${fields(options,suggestion)}<p class="muted">${suggestion?'Pavimento lido do nome do arquivo. Corrija se for outro.':'O nome do arquivo não indica o pavimento.'}</p>`,async()=>resolve(choice()),'Importar');
  bindFields();$(suggestion?'dialogSubmit':'floorName').focus();$('dialog').addEventListener('close',()=>resolve(null),{once:true});
 });
}
// Only the lists change: the open plant stays as it is.
async function moveToFloor(id,floor){
 const file=state.files.find(f=>f.id===id);if(!file||(file.pavimento===floor.pavimento&&floor.depois_de===undefined))return;
 let moved;
 try{moved=await api(`/files/${id}`,{method:'PATCH',body:JSON.stringify({version:file.version,...floor})});}
 finally{
  state.files=await api(`/projects/${state.project}/files`);state.file=state.files.find(f=>f.id===state.file?.id)||null;
  renderFiles();renderTitle();await renderSummary();
 }
 toast(`${moved.name}: ${floorName(moved.pavimento)}.`);
}

// Menu of a plant: one click for the floors already in the project, a form for the others.
files.addEventListener('click',e=>{
 const trigger=e.target.closest('[popovertarget="floorMenu"]');if(!trigger)return;
 if(menu.trigger!==trigger&&menu.matches(':popover-open'))menu.hidePopover();
 const file=state.files.find(f=>f.id===trigger.closest('[data-plant]').dataset.plant),current=file.pavimento||'';
 menu.trigger=trigger;
 menu.innerHTML=`<p class="menu-label">Pavimento da planta</p>${[...new Set([...state.files.map(f=>f.pavimento||'').filter(Boolean),''])].map(name=>`<button type="button" data-floor="${esc(name)}" aria-pressed="${name===current}">${esc(floorName(name))}</button>`).join('')}<button type="button" id="floorOtherBtn">Outro pavimento…</button>`;
 menu.querySelectorAll('[data-floor]').forEach(button=>button.onclick=()=>moveToFloor(file.id,{pavimento:button.dataset.floor}).catch(report));
 $('floorOtherBtn').onclick=async()=>{
  try{
   const {options}=await api(`/projects/${state.project}/floors`);
   modal('Pavimento da planta',`<p><b>${esc(file.name)}</b></p>${fields(options,current)}`,()=>moveToFloor(file.id,choice()));bindFields();
  }catch(error){report(error);}
 };
});

// Dragging does the same as the menu.
let dragged=null;
const target=group=>{for(const floor of files.querySelectorAll('.floor'))floor.classList.toggle('over',floor===group);};
files.addEventListener('dragstart',e=>{dragged=e.target.closest?.('[data-plant]')?.dataset.plant;if(!dragged)return;e.dataTransfer.effectAllowed='move';e.dataTransfer.setData('text/plain',dragged);});
files.addEventListener('dragover',e=>{const group=dragged&&e.target.closest('.floor');if(!group)return;e.preventDefault();e.dataTransfer.dropEffect='move';target(group);});
files.addEventListener('dragleave',e=>{if(!files.contains(e.relatedTarget))target(null);});
files.addEventListener('drop',e=>{const group=dragged&&e.target.closest('.floor');if(!group)return;e.preventDefault();moveToFloor(dragged,{pavimento:group.dataset.floor}).catch(report);});
files.addEventListener('dragend',()=>{dragged=null;target(null);});

}
