import { $, state, esc, icon, disciplines, disciplineName, equipmentName, equipmentOptions, floorName, floorLabel, floorSpan, floorTimes } from './context.js';
import {register,useActions} from './registry.js';
const {askFloor,awaitManualWrites,confirmTipo,mode,api,applyView,clearDetail,fit,modal,projectOptions,renderMarkers,renderRows,renderSummary,report,run,setSidebarCollapsed,syncManualUI,toast}=useActions(["askFloor", "awaitManualWrites", "confirmTipo", "mode", "api", "applyView", "clearDetail", "fit", "modal", "projectOptions", "renderMarkers", "renderRows", "renderSummary", "report", "run", "setSidebarCollapsed", "syncManualUI", "toast"]);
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

register({openSheet,closeSheet,rememberView,activeCategory,pickSymbol,cancelSymbolPick,chooseUpload,currentSearchRegion,init,loadFile,loadPage,loadProject,normalize,renderCatalog,renderFile,renderFiles,renderTitle});
async function init(){const [projects,catalog]=await Promise.all([api('/projects'),api('/catalog')]);state.projects=projects;state.catalog=catalog;renderCatalog();const saved=localStorage.getItem('bauen-q-project');state.project=projects.some(p=>p.id===saved)?saved:projects[0]?.id;projectOptions();if(state.project)await loadProject();else renderFile();}
function renderCatalog(id=$('category').value){$('category').innerHTML=equipmentOptions(id);syncManualUI();}
$('newProject').onclick=()=>modal('Novo levantamento','<label>Nome do projeto<input id="projectName" required maxlength="200" placeholder="Ex.: Ourânia · Pavimento térreo" autofocus></label>',async()=>{const p=await api('/projects',{method:'POST',body:JSON.stringify({name:$('projectName').value})});state.projects.unshift(p);state.project=p.id;projectOptions();await loadProject();},'Criar projeto');
$('projectSelect').onchange=()=>run(async()=>{state.project=$('projectSelect').value;projectOptions();await loadProject();});
$('newCategory').onclick=()=>newCategory();
$('mergeCategory').onclick=()=>mergeCategory();
// The same device registered twice: everything of the repeated one goes to the one that stays.
function mergeCategory(){
 const own=state.catalog.filter(c=>c.id.startsWith('CUSTOM-'));
 if(!own.length){toast('Só um equipamento cadastrado por você pode ser juntado em outro. Ainda não há nenhum.');return;}
 const options=(list,chosen)=>list.map(c=>`<option value="${esc(c.id)}"${c.id===chosen?' selected':''}>${esc(equipmentName(c))}</option>`).join('');
 modal('Juntar equipamentos',`<label>Equipamento repetido<select id="mergeFrom">${options(own,own[0].id)}</select></label><label>Juntar em<select id="mergeInto"></select></label><p class="muted" id="mergeNote"></p>`,async()=>{
  const from=state.catalog.find(c=>c.id===$('mergeFrom').value);
  const r=await api(`/catalog/${encodeURIComponent(from.id)}/merge`,{method:'POST',body:JSON.stringify({into:$('mergeInto').value})});
  state.catalog=await api('/catalog');renderCatalog($('category').value===from.id?$('mergeInto').value:undefined);
  if(state.file)await loadFile();
  toast(`${r.nome_antigo} juntado em ${r.nome}.${r.repetidos?` ${r.repetidos} ponto(s) repetido(s) saíram da contagem.`:''}`);
 },'Juntar');
 const sync=()=>{
  const from=state.catalog.find(c=>c.id===$('mergeFrom').value),others=state.catalog.filter(c=>c.id!==from.id);
  const keep=$('mergeInto').value&&$('mergeInto').value!==from.id?$('mergeInto').value:others.find(c=>c.name.toLowerCase().includes(from.name.split(' ')[0].toLowerCase()))?.id;
  $('mergeInto').innerHTML=options(others,keep);
  $('mergeNote').textContent=`Os pontos, os desenhos de Meus símbolos e as decisões da legenda de ${from.name} passam para ${state.catalog.find(c=>c.id===$('mergeInto').value).name}, e ${from.name} sai do catálogo. Fica no Histórico.`;
 };
 $('mergeFrom').onchange=()=>{$('mergeInto').value='';sync();};$('mergeInto').onchange=sync;sync();
}
// New equipment, optionally with its symbol picked on the open plant: the survey then looks for that drawing.
// Picking closes the dialog; a click on the symbol or a box around it brings the dialog back with the crop.
let symbolDraft=null;
function symbolCrop(symbol){
 const pad=Math.max(symbol.width,symbol.height)*.4,x=Math.max(0,symbol.x-pad),y=Math.max(0,symbol.y-pad);
 const params=new URLSearchParams({x,y,width:Math.min(1,symbol.x+symbol.width+pad)-x,height:Math.min(1,symbol.y+symbol.height+pad)-y,scale:4});
 return `<img class="legend-symbol" alt="Símbolo escolhido" src="/api/v1/files/${encodeURIComponent(symbol.file_id)}/pages/${symbol.page}/detail?${params}">`;
}
function newCategory(draft={}){
 const list=disciplines(),pdf=state.file?.kind==='pdf'&&state.file.status==='ready',symbol=draft.symbol;
 const field=`<fieldset class="symbol-field"><legend>Símbolo <span class="muted">(opcional)</span></legend><div class="symbol-pick">${symbol?symbolCrop(symbol):'<span class="symbol-empty" aria-hidden="true"></span>'}<div><p class="muted">${symbol?'O levantamento procura este desenho nas plantas.':pdf?'Escolha o desenho na planta aberta para o levantamento achar os iguais.':'Abra uma planta em PDF para escolher o desenho.'}</p><button type="button" id="newSymbol"${pdf?'':' disabled'}>${symbol?'Escolher outro':'Selecionar na planta'}</button>${symbol?' <button type="button" id="newSymbolClear">Tirar</button>':''}</div></div></fieldset>`;
 modal('Cadastrar equipamento',`${list.length>1?`<label>Disciplina<select id="newDisc">${list.map(d=>`<option${d===draft.discipline?' selected':''}>${esc(d)}</option>`).join('')}</select></label>`:''}<label>Nome do equipamento<input id="newName" required maxlength="200" placeholder="Ex.: Módulo monitor endereçável" value="${esc(draft.name||'')}"></label><label>Cor da marcação<input id="newColor" type="color" value="${esc(draft.color||'#195bdb')}"></label>${field}<label class="checkline" id="newAnywayLine" hidden><input id="newAnyway" type="checkbox"> É outro equipamento: cadastrar mesmo assim</label>`,async()=>{
  // A name like one already in the catalog asks first: the same device twice splits its count.
  const body={discipline:$('newDisc')?.value,name:$('newName').value,color:$('newColor').value,...(symbol?{symbol}:{}),...($('newAnyway').checked?{parecido_ok:true}:{})};
  let r;
  try{r=await api('/catalog',{method:'POST',body:JSON.stringify(body)});}
  catch(error){if(error.data?.parecido)$('newAnywayLine').hidden=false;throw error;}
  state.catalog=await api('/catalog');renderCatalog(r.id);
  if(r.amostra)toast('Equipamento cadastrado com o símbolo: o próximo levantamento procura os iguais.');
 },'Cadastrar');
 const values=()=>({discipline:$('newDisc')?.value,name:$('newName').value,color:$('newColor').value});
 $('newSymbol').onclick=()=>{symbolDraft={...values(),file:state.file.id,page:state.page};$('dialog').close();mode('symbol');$('viewer').focus({preventScroll:true});$('viewerCaption').textContent='Clique no símbolo ou arraste em volta dele · Esc cancela';toast('Clique no símbolo do equipamento na planta, ou arraste em volta dele.');};
 if(symbol)$('newSymbolClear').onclick=()=>{const v=values();$('dialog').close();newCategory(v);};
 if(!draft.name)$('newName').focus();
}
// Called by the plant in symbol mode: a click (point) or a dragged box, both as page fractions.
async function pickSymbol({box,point}){
 const draft=symbolDraft;if(!draft)return;
 if(draft.file!==state.file?.id||draft.page!==state.page){cancelSymbolPick('A planta mudou. Escolha o símbolo de novo.');return;}
 if(point){
  const {caixa}=await api(`/files/${draft.file}/symbol?page=${draft.page}&x=${point.x}&y=${point.y}`);
  if(!caixa){toast('Nenhum símbolo neste ponto. Clique sobre o desenho ou arraste em volta dele.');return;}
  box=caixa;
 }
 const x=Math.max(0,box.x),y=Math.max(0,box.y),width=Math.min(1,box.x+box.width)-x,height=Math.min(1,box.y+box.height)-y;
 if(width<.0005||height<.0005){toast('Arraste em volta do símbolo, dentro da página.');return;}
 symbolDraft=null;mode('pan');
 newCategory({...draft,symbol:{file_id:draft.file,page:draft.page,x,y,width,height}});
}
function cancelSymbolPick(message){const draft=symbolDraft;symbolDraft=null;mode('pan');if(message)toast(message);// After the key or click that ended the pick, so that Esc does not also close the dialog again.
 if(draft)setTimeout(()=>newCategory(draft));}
async function loadProject(){await awaitManualWrites();loadedViewKey=null;openTabs=[];tabViews.clear();tabPages.clear();mode('pan');localStorage.setItem('bauen-q-project',state.project);state.floor=null;state.files=await api(`/projects/${state.project}/files`);state.file=state.files[0]||null;state.page=0;state.selected.clear();fileList.replaceChildren();renderFiles();await loadFile();}
function fileDetail(file){
 const pages=file.metadata.pages.length;
 return `${file.kind.toUpperCase()} · ${file.status==='awaiting_conversion'?'aguardando DXF':pages===1?'1 página':pages+' páginas'}`;
}
function renderTitle(){const f=state.file;$('fileTitle').textContent=f?.name||'Nenhuma planta aberta';$('fileTitle').title=f?.name||'';$('fileKind').textContent=f?fileDetail(f)+(f.pavimento?' · '+floorLabel(f.pavimento,f.pavimento_repeticoes,f.pavimento_intervalo):''):state.files.length?'Escolha uma planta para continuar':'Importe uma planta para começar';}
// Plants come from the server in the order of their floors. A folder per discipline holds its floors;
// each plant can be dragged to another floor or folder.
function renderFiles(){
 const activeId=state.file?.id;
 const previousId=fileList.querySelector('.file.active')?.dataset.file;
 const focusedId=document.activeElement?.dataset?.file;
 const previousScroll=fileList.scrollTop;
 const key=(discipline,floor)=>floor===undefined?'d:'+discipline:'f:'+discipline+'\n'+floor;
 const folded=new Set([...fileList.querySelectorAll('details:not([open])')].map(group=>key(group.closest('.discipline').dataset.discipline,group.dataset.floor)));
 $('fileCount').textContent=state.files.length;
 const folders=new Map();
 for(const file of state.files){
  const floors=folders.get(file.disciplina||'')||new Map();folders.set(file.disciplina||'',floors);
  floors.set(file.pavimento||'',[...(floors.get(file.pavimento||'')||[]),file]);
 }
 // Disciplines by name, the plants without one at the end.
 const order=[...folders].sort(([a],[b])=>(a==='')-(b==='')||a.localeCompare(b,'pt-BR'));
 if(activeId&&activeId!==previousId){const f=state.file;folded.delete(key(f.disciplina||''));folded.delete(key(f.disciplina||'',f.pavimento||''));}
 const plant=file=>{
  const active=file.id===activeId;
  return `<div class="plant" data-plant="${esc(file.id)}" draggable="true"><button type="button" class="file${active?' active':''}" data-file="${esc(file.id)}" aria-current="${active}"><span class="file-info">${esc(file.name)}<small>${esc(fileDetail(file))}</small></span></button><button type="button" class="icon-btn" popovertarget="floorMenu" aria-expanded="false" title="Mudar pavimento ou disciplina" aria-label="Mudar o pavimento ou a disciplina de ${esc(file.name)}">${icon('ellipsis')}</button></div>`;
 };
 // A floor that repeats shows which floors it stands for, so a typical floor is not taken for one floor.
 const repeats=([file])=>floorTimes(file.pavimento_repeticoes||1,file.pavimento_intervalo);
 const serves=([file])=>`${file.pavimento_intervalo?`Pavimento tipo: a mesma planta vale do ${floorSpan(file.pavimento_intervalo)} pavimento e`:'Pavimento repetido:'} conta ${file.pavimento_repeticoes} vezes no total`;
 const floor=discipline=>([floor,files])=>`<details class="floor" data-floor="${esc(floor)}"${folded.has(key(discipline,floor))?'':' open'}><summary>${icon('chevron-right')}<span>${esc(floorName(floor))}</span>${repeats(files)?`<em class="floor-repeat" title="${esc(serves(files))}">${esc(repeats(files))}</em>`:''}<small>${files.length}</small></summary>${files.map(plant).join('')}</details>`;
 fileList.innerHTML=order.map(([discipline,floors])=>`<details class="discipline" data-discipline="${esc(discipline)}"${folded.has(key(discipline))?'':' open'}><summary>${icon('folder')}${icon('folder-open')}<span>${esc(disciplineName(discipline))}</span><small>${[...floors.values()].flat().length}</small></summary>${[...floors].map(floor(discipline)).join('')}</details>`).join('')||'<p class="muted">Nenhuma planta neste projeto.</p>';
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
// A title that says the plant is a typical floor is confirmed once the plant is open.
const confirmRead=r=>{if(r?.pavimento_tipo)confirmTipo(r.id,r.pavimento_tipo).catch(report);};
$('fileInput').onchange=async e=>{const file=e.target.files[0];e.target.value='';if(!file)return;let floor;try{floor=await askFloor(file.name);}catch(error){report(error);}if(!floor)return;let r;await run(async()=>{await awaitManualWrites();rememberView();const fd=new FormData();fd.append('file',file);for(const [key,value] of Object.entries(floor))fd.append(key,value);r=await api(`/projects/${state.project}/files`,{method:'POST',body:fd});state.files=await api(`/projects/${state.project}/files`);state.file=state.files.find(f=>f.id===r.id);state.page=0;renderFiles();await loadFile();if(state.file?.status==='ready'&&innerWidth<=1200)setSidebarCollapsed(true);toast(r.status==='awaiting_conversion'?'DWG preservado. Vincule o DXF para continuar.':'Planta importada. Confira as informações do arquivo.');},'Importando e preparando a planta…');confirmRead(r);};
$('convertedBtn').onclick=()=>$('convertedInput').click();
$('convertedInput').onchange=async e=>{const file=e.target.files[0];e.target.value='';if(!file)return;let r;await run(async()=>{const fd=new FormData();fd.append('file',file);r=await api(`/files/${state.file.id}/converted`,{method:'POST',body:fd});state.files=await api(`/projects/${state.project}/files`);state.file=state.files.find(f=>f.id===state.file.id);renderFiles();await loadFile();toast('DXF vinculado. Confira os blocos e a equivalência ao DWG.');},'Validando DXF convertido…');confirmRead(r);};
function normalize(value){return String(value||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase();}
function activeCategory(){return state.catalog.find(item=>item.id===$('category').value);}
function currentSearchRegion(){const v=state.view;const x=Math.max(0,v.x/state.baseW),y=Math.max(0,v.y/state.baseH);const right=Math.min(1,(v.x+v.w)/state.baseW),bottom=Math.min(1,(v.y+v.h)/state.baseH);return {x,y,width:right-x,height:bottom-y};}

}
