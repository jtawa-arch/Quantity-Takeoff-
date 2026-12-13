import { $, state, ns, statusNames, esc, quickActions } from './context.js';
import {actions,register,useActions} from './registry.js';
const {category,chooseUpload,modal,mode,openSymbolLibrary,reflowViewer,renderCatalog,replayEdit,run,saveProject,setFocus,setReviewCollapsed,setSidebarCollapsed,syncManualUI,toast}=useActions(["category", "chooseUpload", "modal", "mode", "openSymbolLibrary", "reflowViewer", "renderCatalog", "replayEdit", "run", "saveProject", "setFocus", "setReviewCollapsed", "setSidebarCollapsed", "syncManualUI", "toast"]);
export function initialize(){
register({openManualFromRail,openProjectPanel,openReviewFromRail,requestRailDrawing,setRailActive,showReviewTab});
function showReviewTab(quantities){
 $('quantitiesPane').hidden=!quantities;$('occurrencesPane').hidden=quantities;
 for(const [id,on] of [['quantitiesTab',quantities],['occurrencesTab',!quantities]]){$(id).classList.toggle('active',on);$(id).setAttribute('aria-pressed',String(on));}
}
$('quantitiesTab').onclick=()=>showReviewTab(true);$('occurrencesTab').onclick=()=>showReviewTab(false);
$('category').onchange=syncManualUI;
$('manualCategory').onchange=()=>renderCatalog($('manualCategory').value);
$('finishManual').onclick=()=>mode('pan');
// Rail actions open a destination; collapse remains an explicit panel control.
function setRailActive(id){
 for(const button of document.querySelectorAll('.nav-rail button')){
  const active=button.id===id;button.classList.toggle('rail-active',active);if(active)button.setAttribute('aria-current','page');else button.removeAttribute('aria-current');
 }
}
function openProjectPanel(){
 setFocus(false);setSidebarCollapsed(false);mode('pan');setRailActive('railProject');
 if(innerWidth<=1000)setReviewCollapsed(true);
 $('sidebar').scrollTo({top:0});$('sidebar').scrollIntoView({block:'nearest',behavior:'auto'});
 requestAnimationFrame(()=>$('newProject').focus({preventScroll:true}));
}
function requestRailDrawing(title,pdfOnly=false){
 const waiting=state.file?.status==='awaiting_conversion'&&!pdfOnly;
 modal(title,`<p>${!state.project?'Crie um projeto e importe uma planta para começar.':waiting?'Este DWG precisa do DXF convertido para permitir marcações.':pdfOnly?'Abra ou importe uma planta PDF para usar esta ferramenta.':'Abra ou importe uma planta para marcar os equipamentos.'}</p><div class="rail-dialog-actions"><button type="button" id="railChooseDrawing" class="primary">${!state.project?'Criar projeto':waiting?'Vincular DXF convertido':'Importar '+(pdfOnly?'PDF':'planta')}</button>${state.files.length?'<button type="button" id="railExistingDrawing">Escolher arquivo do projeto</button>':''}</div>`);
 $('railChooseDrawing').onclick=()=>{$('dialog').close();openProjectPanel();if(waiting)$('convertedBtn').click();else chooseUpload();};
 if($('railExistingDrawing'))$('railExistingDrawing').onclick=()=>{$('dialog').close();openProjectPanel();$('files').scrollIntoView({block:'nearest'});};
}
function openManualFromRail(){
 if(state.file?.status!=='ready'){requestRailDrawing('Marcação manual');return;}
 // On narrow screens the floating review panel would cover the drawing.
 if(innerWidth<=1000)setReviewCollapsed(true);
 mode('count');setRailActive('railManual');
 $('manualBar').scrollIntoView({block:'nearest',behavior:'auto'});
 requestAnimationFrame(()=>$('manualCategory').focus({preventScroll:true}));
 toast('Marcação manual ativa. Escolha o equipamento acima da planta e clique nos dispositivos.');
}
function openReviewFromRail(){
 setFocus(false);mode('pan');setReviewCollapsed(false);showReviewTab(true);setRailActive('railReview');
 $('reviewPanel').scrollIntoView({block:'nearest',behavior:'auto'});
 requestAnimationFrame(()=>$('quantitiesTab').focus({preventScroll:true}));
}
$('railProject').onclick=openProjectPanel;
$('railManual').onclick=openManualFromRail;
$('railReview').onclick=openReviewFromRail;
$('railSymbols').onclick=()=>run(openSymbolLibrary,'Abrindo biblioteca…');
$('railHelp').onclick=()=>{setRailActive('railHelp');$('helpBtn').click();};
setRailActive('railProject');
document.addEventListener('keydown',e=>{
 if(!e.ctrlKey&&!e.metaKey)return;
 const key=e.key.toLowerCase();
 if(key==='s'){e.preventDefault();if(!e.repeat)saveProject();return;}
 const typing=e.target.isContentEditable||e.target.tagName==='TEXTAREA'||(e.target.tagName==='INPUT'&&!['checkbox','radio','range','color','button','submit'].includes(e.target.type));
 if(typing||$('dialog').open||$('commandDialog').open||!['z','y'].includes(key))return;
 e.preventDefault();if(e.repeat||state.busy)return;
 replayEdit(key==='y'||(key==='z'&&e.shiftKey)?'redo':'undo');
});
window.addEventListener('beforeunload',e=>{if(actions.hasManualWrites()){e.preventDefault();e.returnValue='';}});
new ResizeObserver(()=>requestAnimationFrame(reflowViewer)).observe($('viewer'));

}
