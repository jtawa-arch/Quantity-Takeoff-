import { $, state } from './context.js';
import {actions,register,useActions} from './registry.js';
const {mode,reflowViewer,renderCatalog,replayEdit,saveProject,setFocus,setReviewCollapsed,setSidebarCollapsed,syncManualUI,toast}=useActions(["mode", "reflowViewer", "renderCatalog", "replayEdit", "saveProject", "setFocus", "setReviewCollapsed", "setSidebarCollapsed", "syncManualUI", "toast"]);
export function initialize(){
register({openProjectPanel,openReview,requestPlant,showReviewTab});
function showReviewTab(quantities){
 $('quantitiesPane').hidden=!quantities;$('occurrencesPane').hidden=quantities;
 for(const [id,on] of [['quantitiesTab',quantities],['occurrencesTab',!quantities]]){$(id).classList.toggle('active',on);$(id).setAttribute('aria-pressed',String(on));}
}
$('quantitiesTab').onclick=()=>showReviewTab(true);$('occurrencesTab').onclick=()=>showReviewTab(false);
$('category').onchange=syncManualUI;
$('manualCategory').onchange=()=>renderCatalog($('manualCategory').value);
$('finishManual').onclick=()=>mode('pan');
// The rail button opens and closes the panel where projects and plants are chosen and imported.
function openProjectPanel(){
 setFocus(false);setSidebarCollapsed(false);
 if(innerWidth<=1000)setReviewCollapsed(true);
 $('sidebar').scrollTo({top:0});
 requestAnimationFrame(()=>$('newProject').focus({preventScroll:true}));
}
$('railProject').onclick=()=>$('railProject').getAttribute('aria-expanded')==='true'?setSidebarCollapsed(true):openProjectPanel();
// A tool without a plant says what is missing and opens the panel instead of offering another import button.
function requestPlant(pdfOnly=false){
 if(state.project&&state.file?.status==='awaiting_conversion'&&!pdfOnly){toast('Vincule o DXF convertido para usar este DWG.');return;}
 toast(!state.project?'Crie um projeto e importe uma planta para começar.':pdfOnly?'Abra ou importe uma planta em PDF para usar esta ferramenta.':'Abra ou importe uma planta para usar esta ferramenta.');
 openProjectPanel();
}
function openReview(){
 setFocus(false);setReviewCollapsed(false);showReviewTab(true);
 requestAnimationFrame(()=>$('quantitiesTab').focus({preventScroll:true}));
}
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
