import { $, state, esc, disciplines, disciplineName, floorName } from './context.js';
import {register,useActions} from './registry.js';
const {api,floorTipo,modal,renderFiles,renderSummary,renderTitle,report,toast}=useActions(["api", "floorTipo", "modal", "renderFiles", "renderSummary", "renderTitle", "report", "toast"]);
export function initialize(){
register({askFloor,moveToFloor,editTipo,confirmTipo});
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

// The typical floor: from which floor to which it goes in the building, and how many times it counts.
// The range fills in the times; they can be fewer (only the odd floors), never more.
const number=n=>n.toLocaleString('pt-BR');
function tipoFields({repeticoes=1,intervalo=null}={}){
 return `<fieldset class="tipo-span"><legend>De qual a qual pavimento</legend><label>Do<input id="tipoFrom" type="number" min="1" max="999" step="1" inputmode="numeric" value="${intervalo?.de??''}"></label><label>ao<input id="tipoTo" type="number" min="2" max="999" step="1" inputmode="numeric" value="${intervalo?.ate??''}"></label><span>º pavimento</span></fieldset>`
  +`<label>Quantas vezes conta no total?<input id="floorRepeat" type="number" min="1" max="999" step="1" required value="${repeticoes}"></label>`
  +'<p class="muted">Do 1º ao 10º pavimento conta 10 vezes; só os ímpares, 5. Na aba do pavimento, a planta conta uma vez; no total do projeto, na matriz e na exportação, as quantidades dele são multiplicadas. Sem intervalo, use 1 para contar uma vez.</p>';
}
function bindTipo(){
 const from=$('tipoFrom'),to=$('tipoTo'),times=$('floorRepeat');
 const limits=()=>{
  const de=Number(from.value),ate=Number(to.value),both=!!(from.value&&to.value);
  from.required=to.required=!!(from.value||to.value);to.min=String(Math.max(2,de+1));
  times.min=both?'2':'1';times.max=both&&ate>de?String(ate-de+1):'999';
 };
 from.oninput=to.oninput=()=>{limits();const de=Number(from.value),ate=Number(to.value);if(from.value&&to.value&&ate>de)times.value=String(ate-de+1);};
 limits();
}
const tipoChoice=()=>({repeticoes:Number($('floorRepeat').value),intervalo:$('tipoFrom').value&&$('tipoTo').value?{de:Number($('tipoFrom').value),ate:Number($('tipoTo').value)}:null});
const unchanged=(choice,current)=>choice.repeticoes===current.repeticoes&&JSON.stringify(choice.intervalo)===JSON.stringify(current.intervalo);
// Where the reading found the text: over the drawing, in the title block in the corner, or in both.
const where=reading=>{const onde=reading?.onde||[];return onde.length>1?'no título da planta e no carimbo':onde[0]==='carimbo'?'no carimbo':onde[0]==='titulo'?'no título da planta':'na planta';};
// A floor written any way is the same floor, as on the server. 'Pavimento tipo' does not say which one.
const plain=name=>(name||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/[ºª°.]/g,' ').toUpperCase().split(/\s+/).filter(Boolean).join(' ');
const generic=name=>/^(PAVIMENTO )?TIPO$/.test(plain(name));
const taken=(name,except)=>state.files.some(f=>f.pavimento&&f.pavimento!==except&&plain(f.pavimento)===plain(name));
// The floor list follows the floor to its new place in the building; a new name takes the filter along.
async function saveTipo(name,choice,nome){
 const saved=await api(`/projects/${state.project}/floors`,{method:'PATCH',body:JSON.stringify({pavimento:name,...choice,...(nome?{nome}:{})})});
 if(state.floor===name)state.floor=saved.pavimento;
 try{state.files=await api(`/projects/${state.project}/files`);state.file=state.files.find(f=>f.id===state.file?.id)||null;renderFiles();renderTitle();}
 finally{await renderSummary();}
 toast(`${saved.pavimento!==name?`${floorName(name)} agora é ${floorName(saved.pavimento)}`:floorName(saved.pavimento)}: ${saved.intervalo?`do ${saved.intervalo.de}º ao ${saved.intervalo.ate}º, `:''}${saved.repeticoes>1?`conta ${number(saved.repeticoes)} vezes no total`:'conta uma vez'}.`);
}
// The ×N button beside the filter, also on one of the floors of a typical floor.
function editTipo(name,current){
 modal('Repetições do pavimento',`<h3><span>${esc(floorName(name))}</span><button type="button" id="tipoReadBtn" title="Procura no título e no carimbo das plantas deste pavimento de qual a qual pavimento ele vale">Ler na planta</button></h3><p class="muted" id="tipoRead" hidden></p><label class="checkline" id="tipoRenameRow" hidden><input type="checkbox" id="tipoRename"> <span id="tipoRenameText"></span></label>${tipoFields(current)}`,
  ()=>saveTipo(name,tipoChoice(),!$('tipoRenameRow').hidden&&$('tipoRename').checked?$('tipoRename').value:''));
 bindTipo();$('floorRepeat').select();
 $('tipoReadBtn').onclick=()=>readTipo(name).catch(report);
}
// For plants imported before the reading, or a reading turned down at the import. The first plant whose
// title or title block says it is a typical floor fills in the fields; nothing is saved until Salvar.
// When it names the floor otherwise (Pavimento tipo 1 for Pavimento tipo), it offers that name.
async function readTipo(name){
 const button=$('tipoReadBtn'),note=$('tipoRead'),open=()=>button.isConnected&&$('dialog').open;
 const plants=state.files.filter(f=>(f.pavimento||'')===name&&f.status==='ready');
 button.disabled=true;note.hidden=false;note.textContent='Lendo o título e o carimbo das plantas…';$('tipoRenameRow').hidden=true;
 try{
  for(const plant of plants){
   const {pavimento_tipo:reading}=await api(`/files/${plant.id}/pavimento-tipo`);
   if(!open())return;
   if(!reading)continue;
   if(reading.intervalo){$('tipoFrom').value=reading.intervalo.de;$('tipoTo').value=reading.intervalo.ate;$('tipoFrom').oninput();}
   if(reading.repeticoes)$('floorRepeat').value=reading.repeticoes;
   const named=reading.pavimento,other=named&&plain(named)!==plain(name),clash=other&&taken(named,name);
   note.textContent=`${plants.length>1?`Em ${plant.name}, l`:'L'}ido ${where(reading)}: “${reading.trecho}”.${reading.repeticoes?' Confira e salve.':' O texto não diz de qual a qual pavimento: preencha abaixo.'}${clash?` O projeto já tem o ${named}: para juntar os dois, mova as plantas pelo menu de cada uma.`:''}`;
   if(other&&!clash){
    // A floor whose name already says which typical floor it is (Pavimento tipo 2) keeps it unless ticked.
    $('tipoRename').value=named;$('tipoRename').checked=generic(name)||!/tipo/i.test(name);
    $('tipoRenameText').innerHTML=`Chamar o pavimento de <b>${esc(named)}</b>, como na planta`;$('tipoRenameRow').hidden=false;
   }
   $(reading.repeticoes?'dialogSubmit':'tipoFrom').focus();
   return;
  }
  note.textContent=plants.length>1?'Nenhuma planta deste pavimento diz no título ou no carimbo que é pavimento tipo.':'O título e o carimbo da planta não dizem que é pavimento tipo.';
 }catch(error){if(open())note.textContent='Não foi possível ler a planta.';throw error;}
 finally{if(open())button.disabled=false;}
}
// After an import whose title or title block says the plant is a typical floor: the floor, the range and
// the times as read, to confirm or correct. Fechar keeps the plant as it was imported. A floor that already
// counts as the plant says asks nothing.
async function confirmTipo(id,reading){
 const file=state.files.find(f=>f.id===id);if(!file||!reading)return;
 const imported=file.pavimento||'',span=reading.intervalo;
 // The floor that already serves the same floors is the same typical floor, whatever it is called, and
 // the plant goes with the others. Then the floor of the import, unless it is only 'Pavimento tipo' and
 // the plant says which one.
 const serving=span&&state.files.find(f=>f.id!==id&&f.pavimento&&f.pavimento_intervalo?.de===span.de&&f.pavimento_intervalo?.ate===span.ate)?.pavimento;
 const suggested=serving||(/tipo/i.test(imported)&&!(generic(imported)&&!generic(reading.pavimento))?imported:reading.pavimento),current=floorTipo(suggested);
 const read={repeticoes:reading.repeticoes||current.repeticoes,intervalo:reading.intervalo||(reading.repeticoes?null:current.intervalo)};
 if(suggested===imported&&current.repeticoes>1&&unchanged(read,current))return;
 const {options}=await api(`/projects/${state.project}/floors`);
 if(state.files.find(f=>f.id===id)!==file)return;
 const list=options.includes(suggested)?options:[...options.filter(name=>name!=='Cobertura'),suggested,...options.filter(name=>name==='Cobertura')];
 const others=serving&&serving!==imported?` O ${esc(serving)} já vale do ${span.de}º ao ${span.ate}º pavimento.`:'';
 modal('Pavimento tipo na planta',`<p><b>${esc(file.name)}</b></p><p class="muted" id="tipoRead">Lido ${where(reading)}: “${esc(reading.trecho)}”. Confira e corrija se a leitura estiver errada.${others}</p>${fields(list,suggested)}${tipoFields(read)}`,async()=>{
  const tipo=tipoChoice();await moveToFloor(id,choice());
  const floor=state.files.find(f=>f.id===id)?.pavimento||'';
  if(floor&&!unchanged(tipo,floorTipo(floor)))await saveTipo(floor,tipo);
 },'Confirmar');
 bindFields();bindTipo();$(reading.repeticoes?'dialogSubmit':'tipoFrom').focus();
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
