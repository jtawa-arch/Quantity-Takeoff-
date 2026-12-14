import { $, state, esc, icon, disciplines, equipmentOptions, floorName } from './context.js';
import {register,useActions} from './registry.js';
const {askFloor,awaitManualWrites,mode,api,applyView,clearDetail,fit,modal,projectOptions,renderMarkers,renderRows,renderSummary,report,run,setSidebarCollapsed,syncManualUI,toast}=useActions(["askFloor", "awaitManualWrites", "mode", "api", "applyView", "clearDetail", "fit", "modal", "projectOptions", "renderMarkers", "renderRows", "renderSummary", "report", "run", "setSidebarCollapsed", "syncManualUI", "toast"]);
export function initialize(){
let loadedViewKey=null;
let tabProject=null, openTabs=[], tabViews=new Map(), tabPages=new Map();
const fileList=$('files');

fileList.addEventListener('wheel',event=>{
 if(!event.shiftKey||event.ctrlKey||event.metaKey||event.altKey||state.files.length<2)return;
 // Some browsers map Shift + wheel to a horizontal delta.
 const delta=event.deltaY||event.deltaX;
 if(!delta)return;
 event.preventDefault();
 if(state.busy)return;
 const current=state.files.findIndex(file=>file.id===state.file?.id);
 const next=state.files[current<0?0:current+Math.sign(delta)];
 if(next)openSheet(next.id);
},{passive:false});

function rememberView(){if(state.file&&loadedViewKey===state.file.id+':'+state.page){tabViews.set(loadedViewKey,{...state.view});tabPages.set(state.file.id,state.page);}}
function renderTabs(){
 if(tabProject!==state.project){tabProject=state.project;openTabs=[];tabViews.clear();tabPages.clear();}
 openTabs=openTabs.filter(id=>state.files.some(f=>f.id===id));
 if(state.file&&!openTabs.includes(state.file.id))openTabs.push(state.file.id);
 const list=$('sheetTabs');list.innerHTML=openTabs.map(id=>{const f=state.files.find(f=>f.id===id),active=state.file?.id===id;return `<div class="sheet-tab ${active?'active':''}"><button type="button" class="sheet-open" data-tab="${esc(id)}" aria-current="${active?'page':'false'}" title="${esc(f.name)}"><span class="sheet-type">${esc(f.kind.toUpperCase())}</span><span class="sheet-name">${esc(f.name)}</span></button><button type="button" class="sheet-close" data-close-tab="${esc(id)}" aria-label="Fechar aba ${esc(f.name)}" title="Fechar aba (não exclui o arquivo)">${icon('x')}</button></div>`;}).join('');
 list.querySelectorAll('[data-tab]').forEach(b=>b.onclick=()=>openSheet(b.dataset.tab));
 list.querySelectorAll('[data-close-tab]').forEach(b=>b.onclick=()=>closeSheet(b.dataset.closeTab));
}
function openSheet(id){if(id===state.file?.id||!state.files.some(f=>f.id===id))return;return run(async()=>{await awaitManualWrites();rememberView();mode('pan');state.pdfAuto=null;state.file=state.files.find(f=>f.id===id);state.page=tabPages.get(id)||0;state.selected.clear();renderFiles();await loadFile();},'Abrindo planta…');}
function closeSheet(id){if(state.busy)return;if(id!==state.file?.id){openTabs=openTabs.filter(v=>v!==id);renderTabs();return;}return run(async()=>{await awaitManualWrites();rememberView();mode('pan');state.pdfAuto=null;const index=openTabs.indexOf(id);openTabs=openTabs.filter(v=>v!==id);const next=openTabs[Math.min(index,openTabs.length-1)];state.file=state.files.find(f=>f.id===next)||null;state.page=tabPages.get(next)||0;state.selected.clear();renderFiles();await loadFile();},'Fechando aba…');}

register({openSheet,closeSheet,rememberView,activeCategory,chooseUpload,currentSearchRegion,init,loadFile,loadPage,loadProject,normalize,renderCatalog,renderFile,renderFiles,renderTitle});
async function init(){const [projects,catalog]=await Promise.all([api('/projects'),api('/catalog')]);state.projects=projects;state.catalog=catalog;renderCatalog();const saved=localStorage.getItem('bauen-q-project');state.project=projects.some(p=>p.id===saved)?saved:projects[0]?.id;projectOptions();if(state.project)await loadProject();else renderFile();}
function renderCatalog(id=$('category').value){$('category').innerHTML=equipmentOptions(id);syncManualUI();}
$('newProject').onclick=()=>modal('Novo levantamento','<label>Nome do projeto<input id="projectName" required maxlength="200" placeholder="Ex.: Ourânia · Pavimento térreo" autofocus></label>',async()=>{const p=await api('/projects',{method:'POST',body:JSON.stringify({name:$('projectName').value})});state.projects.unshift(p);state.project=p.id;projectOptions();await loadProject();},'Criar projeto');
$('projectSelect').onchange=()=>run(async()=>{state.project=$('projectSelect').value;projectOptions();await loadProject();});
$('newCategory').onclick=()=>{
 const list=disciplines();
 modal('Cadastrar equipamento',`${list.length>1?`<label>Disciplina<select id="newDisc">${list.map(d=>`<option>${esc(d)}</option>`).join('')}</select></label>`:''}<label>Nome do equipamento<input id="newName" required maxlength="200" placeholder="Ex.: Módulo monitor endereçável"></label><label>Cor da marcação<input id="newColor" type="color" value="#195bdb"></label>`,async()=>{const r=await api('/catalog',{method:'POST',body:JSON.stringify({discipline:$('newDisc')?.value,name:$('newName').value,color:$('newColor').value})});state.catalog=await api('/catalog');renderCatalog(r.id);});
};
async function loadProject(){await awaitManualWrites();loadedViewKey=null;openTabs=[];tabViews.clear();tabPages.clear();mode('pan');localStorage.setItem('bauen-q-project',state.project);state.floor=null;state.files=await api(`/projects/${state.project}/files`);state.file=state.files[0]||null;state.page=0;state.selected.clear();fileList.replaceChildren();renderFiles();await loadFile();}
function fileDetail(file){
 const pages=file.metadata.pages.length;
 return `${file.kind.toUpperCase()} · ${file.status==='awaiting_conversion'?'aguardando DXF':pages===1?'1 página':pages+' páginas'}`;
}
function renderTitle(){const f=state.file;$('fileTitle').textContent=f?.name||'Nenhuma planta aberta';$('fileTitle').title=f?.name||'';$('fileKind').textContent=f?fileDetail(f)+(f.pavimento?' · '+f.pavimento:''):state.files.length?'Escolha uma planta para continuar':'Importe uma planta para começar';}
// Plants come from the server in the order of their floors. Each one can be dragged to another group.
function renderFiles(){
 const activeId=state.file?.id;
 const previousId=fileList.querySelector('.file.active')?.dataset.file;
 const focusedId=document.activeElement?.dataset?.file;
 const previousScroll=fileList.scrollTop;
 const folded=new Set([...fileList.querySelectorAll('.floor:not([open])')].map(group=>group.dataset.floor));
 $('fileCount').textContent=state.files.length;
 const floors=new Map();for(const file of state.files)floors.set(file.pavimento||'',[...(floors.get(file.pavimento||'')||[]),file]);
 if(activeId&&activeId!==previousId)folded.delete(state.file.pavimento||'');
 const plant=file=>{
  const active=file.id===activeId;
  return `<div class="plant" data-plant="${esc(file.id)}" draggable="true"><button type="button" class="file${active?' active':''}" data-file="${esc(file.id)}" aria-current="${active}"><span class="file-info">${esc(file.name)}<small>${esc(fileDetail(file))}</small></span></button><button type="button" class="icon-btn" popovertarget="floorMenu" aria-expanded="false" title="Mudar pavimento" aria-label="Mudar o pavimento de ${esc(file.name)}">${icon('ellipsis')}</button></div>`;
 };
 fileList.innerHTML=[...floors].map(([floor,files])=>`<details class="floor" data-floor="${esc(floor)}"${folded.has(floor)?'':' open'}><summary>${icon('chevron-right')}<span>${esc(floorName(floor))}</span><small>${files.length}</small></summary>${files.map(plant).join('')}</details>`).join('')||'<p class="muted">Nenhuma planta neste projeto.</p>';
 fileList.scrollTop=previousScroll;
 fileList.querySelectorAll('[data-file]').forEach(button=>{
  const id=button.dataset.file;
  button.onclick=()=>openSheet(id);
  if(id===focusedId)button.focus({preventScroll:true});
  if(id===activeId&&id!==previousId){
   const row=button.getBoundingClientRect();
   const top=fileList.getBoundingClientRect().top+fileList.clientTop;
   const bottom=top+fileList.clientHeight;
   // Reveal the active row without moving the rest of the sidebar.
   if(row.top<top||row.height>fileList.clientHeight)fileList.scrollTop+=row.top-top;
   else if(row.bottom>bottom)fileList.scrollTop+=row.bottom-bottom;
  }
 });
 renderTabs();
}
async function loadFile(){[state.marks,state.zones]=state.file?await Promise.all([api(`/files/${state.file.id}/marks`),api(`/files/${state.file.id}/zones`)]):[[],[]];state.limit=200;renderFile();await renderSummary();}
function renderFile(){
 renderTabs();
 const f=state.file,ready=f&&f.status==='ready',none=!state.files.length;
 document.body.classList.toggle('has-plant',!!ready);
 // An empty project imports from the middle of the screen; after the first plant, from the panel.
 $('empty').hidden=!none;$('uploadBtn').hidden=none;$('noPlant').hidden=none||!!f;
 if(!f)loadedViewKey=null;
 $('conversion').hidden=!f||ready;$('plan').style.visibility=ready?'visible':'hidden';$('viewerCaption').hidden=!ready;renderTitle();
 if(f&&!ready)$('conversionMessage').textContent=f.metadata.warnings.join(' ');
 $('pageSelect').innerHTML=(f?.metadata.pages||[]).map(p=>`<option value="${p.index}">${esc(p.name)}</option>`).join('');$('pageSelect').value=state.page;
 const layers=f?.metadata.layers||[];
 $('layerFilter').innerHTML='<option value="">Todos os layers</option>'+layers.map(l=>`<option value="${esc(l.name)}">${esc(l.name)}${l.off||l.frozen?' (oculto)':''}</option>`).join('');$('layerFilter').hidden=!layers.length;
 loadPage();
}
function loadPage(){clearDetail();const page=state.file?.metadata.pages[state.page];state.selected.clear();if(page){state.baseW=1000;state.baseH=1000*page.height/page.width;$('drawing').setAttribute('href',`/api/v1/files/${state.file.id}/pages/${state.page}/drawing`);$('drawing').setAttribute('width',state.baseW);$('drawing').setAttribute('height',state.baseH);$('drawing').setAttribute('preserveAspectRatio','none');const key=state.file.id+':'+state.page;if(loadedViewKey!==key){loadedViewKey=key;const saved=tabViews.get(key);if(saved){state.view={...saved};applyView();}else fit();}else applyView();}renderRows();renderMarkers();window.dispatchEvent(new Event('bauen-page-change'));}
$('pageSelect').onchange=()=>{rememberView();state.page=Number($('pageSelect').value);if(state.file)tabPages.set(state.file.id,state.page);state.limit=200;loadPage();};
$('drawing').addEventListener('error',()=>toast('Falha ao carregar a planta. Confira o terminal.'));
function chooseUpload(){if(!state.project){$('newProject').click();return;}$('fileInput').click();}
$('uploadBtn').onclick=$('emptyImport').onclick=chooseUpload;
$('fileInput').onchange=async e=>{const file=e.target.files[0];e.target.value='';if(!file)return;let floor;try{floor=await askFloor(file.name);}catch(error){report(error);}if(!floor)return;run(async()=>{await awaitManualWrites();rememberView();const fd=new FormData();fd.append('file',file);for(const [key,value] of Object.entries(floor))fd.append(key,value);const r=await api(`/projects/${state.project}/files`,{method:'POST',body:fd});state.files=await api(`/projects/${state.project}/files`);state.file=state.files.find(f=>f.id===r.id);state.page=0;renderFiles();await loadFile();if(state.file?.status==='ready'&&innerWidth<=1200)setSidebarCollapsed(true);toast(r.status==='awaiting_conversion'?'DWG preservado. Vincule o DXF para continuar.':'Planta importada. Confira as informações do arquivo.');},'Importando e preparando a planta…');};
$('convertedBtn').onclick=()=>$('convertedInput').click();
$('convertedInput').onchange=e=>{const file=e.target.files[0];e.target.value='';if(!file)return;run(async()=>{const fd=new FormData();fd.append('file',file);await api(`/files/${state.file.id}/converted`,{method:'POST',body:fd});state.files=await api(`/projects/${state.project}/files`);state.file=state.files.find(f=>f.id===state.file.id);renderFiles();await loadFile();toast('DXF vinculado. Confira os blocos e a equivalência ao DWG.');},'Validando DXF convertido…');};
function normalize(value){return String(value||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase();}
function activeCategory(){return state.catalog.find(item=>item.id===$('category').value);}
function currentSearchRegion(){const v=state.view;const x=Math.max(0,v.x/state.baseW),y=Math.max(0,v.y/state.baseH);const right=Math.min(1,(v.x+v.w)/state.baseW),bottom=Math.min(1,(v.y+v.h)/state.baseH);return {x,y,width:right-x,height:bottom-y};}

}
