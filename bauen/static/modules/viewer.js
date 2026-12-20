import { $, state } from './context.js';
import {register,useActions} from './registry.js';
const {rememberView,api,cancelSymbolPick,finishZoneDrawing,pickSymbol,report,queueManualPoint,removePoint,renderMarkers,renderRows,requestPlant,runPdfAutomatic,setReviewCollapsed,syncManualUI,toast,visibleMarks}=useActions(["rememberView", "api", "cancelSymbolPick", "finishZoneDrawing", "pickSymbol", "report", "queueManualPoint", "removePoint", "renderMarkers", "renderRows", "requestPlant", "runPdfAutomatic", "setReviewCollapsed", "syncManualUI", "toast", "visibleMarks"]);
export function initialize(){
register({applyView,clearDetail,fit,mode,refreshDetail,scheduleDetail,svgPoint,zoom});
let viewFrame=0;
let detailTimer, detailEpoch=0, detailBusy=false, detailUrl=null;
function fit(){const box=$('viewer');const ratio=box.clientWidth/box.clientHeight;let w=state.baseW*1.06,h=state.baseH*1.06;if(w/h<ratio)w=h*ratio;else h=w/ratio;state.view={x:(state.baseW-w)/2,y:(state.baseH-h)/2,w,h};applyView();}
function applyView(){rememberView();const v=state.view;$('plan').setAttribute('viewBox',`${v.x} ${v.y} ${v.w} ${v.h}`);$('zoomValue').textContent=`${Math.round(state.baseW/v.w*100)}%`;if(!viewFrame)viewFrame=requestAnimationFrame(()=>{viewFrame=0;renderMarkers();});scheduleDetail();}
function svgPoint(event){const point=$('plan').createSVGPoint();point.x=event.clientX;point.y=event.clientY;return point.matrixTransform($('plan').getScreenCTM().inverse());}
function zoom(factor,point){const v=state.view,next=Math.max(state.baseW/60,Math.min(state.baseW*4,v.w*factor));factor=next/v.w;point=point||{x:v.x+v.w/2,y:v.y+v.h/2};state.view={x:point.x+(v.x-point.x)*factor,y:point.y+(v.y-point.y)*factor,w:next,h:v.h*factor};applyView();}
$('zoomIn').onclick=()=>zoom(.75);$('zoomOut').onclick=()=>zoom(1.33);$('fitBtn').onclick=fit;
// Two clicks of the middle button fit the whole plant. The default of that button is the browser's auto scroll.
let middleClick=-Infinity;
$('viewer').addEventListener('mousedown',e=>{if(e.button===1)e.preventDefault();});
$('viewer').addEventListener('auxclick',e=>{
 if(e.button!==1||state.busy||!state.file?.metadata.pages.length)return;
 e.preventDefault();
 const twice=e.timeStamp-middleClick<=350;
 middleClick=twice?-Infinity:e.timeStamp;if(twice)fit();
});
$('plan').addEventListener('wheel',e=>{if(!state.file?.metadata.pages.length)return;e.preventDefault();zoom(e.deltaY>0?1.12:.89,svgPoint(e));},{passive:false});
function mode(value){
 if(['count','erase'].includes(value)&&state.file?.status!=='ready'){requestPlant();return;}
 // On narrow screens the floating review panel would cover the drawing.
 if(value==='count'&&innerWidth<=1000)setReviewCollapsed(true);
 // Leaving the symbol pick in any way (Esc, a tool key, another plant) brings back Cadastrar equipamento.
 const leaving=state.mode==='symbol'&&value!=='symbol';
 state.mode=value;document.body.dataset.tool=value;$('plan').setAttribute('class',value);
 document.querySelectorAll('[data-mode]').forEach(b=>{b.classList.toggle('active',b.dataset.mode===value);b.setAttribute('aria-pressed',String(b.dataset.mode===value));});
 syncManualUI();
 if(leaving)cancelSymbolPick();
}
document.querySelectorAll('[data-mode]').forEach(b=>b.onclick=()=>mode(b.dataset.mode));
let drag;
$('plan').onpointerdown=e=>{if(state.busy||state.file?.status!=='ready'||!state.file?.metadata.pages.length||e.button!==0)return;$('viewer').focus();const point=svgPoint(e);drag={point,clientX:e.clientX,clientY:e.clientY,view:{...state.view},target:e.target.closest('[data-id]')?.dataset.id,shift:e.shiftKey,moved:false};$('plan').setPointerCapture(e.pointerId);if(['select','template','zone','symbol'].includes(state.mode)){$('selectionBox').setAttribute('x',point.x);$('selectionBox').setAttribute('y',point.y);$('selectionBox').setAttribute('width',0);$('selectionBox').setAttribute('height',0);$('selectionBox').setAttribute('visibility','visible');}};
$('plan').onpointermove=e=>{if(!drag)return;const moved=Math.hypot(e.clientX-drag.clientX,e.clientY-drag.clientY);if(moved>4)drag.moved=true;if(state.mode==='pan'||state.mode==='count'||state.mode==='erase'){const scale=$('plan').getScreenCTM().a;state.view={...drag.view,x:drag.view.x-(e.clientX-drag.clientX)/scale,y:drag.view.y-(e.clientY-drag.clientY)/scale};applyView();}else if(['select','template','zone','symbol'].includes(state.mode)){const p=svgPoint(e);$('selectionBox').setAttribute('x',Math.min(p.x,drag.point.x));$('selectionBox').setAttribute('y',Math.min(p.y,drag.point.y));$('selectionBox').setAttribute('width',Math.abs(p.x-drag.point.x));$('selectionBox').setAttribute('height',Math.abs(p.y-drag.point.y));}};
$('plan').onpointerup=e=>{if(!drag)return;const d=drag;drag=null;$('selectionBox').setAttribute('visibility','hidden');const p=svgPoint(e),box={x:Math.min(d.point.x,p.x)/state.baseW,y:Math.min(d.point.y,p.y)/state.baseH,width:Math.abs(p.x-d.point.x)/state.baseW,height:Math.abs(p.y-d.point.y)/state.baseH};if(state.mode==='zone'){if(d.moved)finishZoneDrawing(box);else toast('Arraste para delimitar a área excluída.');}else if(state.mode==='symbol'){pickSymbol(d.moved?{box}:{point:{x:p.x/state.baseW,y:p.y/state.baseH}}).catch(report);}else if(state.mode==='template'){if(!d.moved){toast(state.pdfAuto?.template?'Arraste para marcar a região da busca.':'Arraste em volta de um único símbolo para usar como amostra.');return;}runPdfAutomatic(box);}else if(state.mode==='select'&&d.moved){if(!d.shift)state.selected.clear();visibleMarks().forEach(m=>{const x=m.x*state.baseW,y=m.y*state.baseH;if(x>=Math.min(d.point.x,p.x)&&x<=Math.max(d.point.x,p.x)&&y>=Math.min(d.point.y,p.y)&&y<=Math.max(d.point.y,p.y))state.selected.add(m.id);});renderRows();renderMarkers();}else if(!d.moved&&d.target&&state.mode==='erase'){removePoint(d.target);}else if(!d.moved&&d.target){if(d.shift){state.selected.has(d.target)?state.selected.delete(d.target):state.selected.add(d.target);}else state.selected=new Set([d.target]);renderRows();renderMarkers();}else if(!d.moved&&state.mode==='count'){queueManualPoint(p);}};
$('plan').onpointercancel=()=>{drag=null;$('selectionBox').setAttribute('visibility','hidden');};
document.addEventListener('keydown',e=>{if(['INPUT','SELECT','TEXTAREA'].includes(e.target.tagName)||$('dialog').open||$('commandDialog').open||document.querySelector('.quick-menu:popover-open'))return;const key=e.key.toLowerCase();if(['v','c','s','e'].includes(key)&&!e.ctrlKey&&!e.metaKey){e.preventDefault();mode({v:'pan',c:'count',s:'select',e:'erase'}[key]);}if(e.key==='Escape'){if(state.mode==='symbol'){e.preventDefault();mode('pan');}else if(['template','count','erase','zone'].includes(state.mode)){state.pdfAuto=null;mode('pan');}else $('clearBtn').click();}});
// Progressive detail: one in-flight request, debounce and discard stale results.
function clearDetail(){
  detailEpoch++;clearTimeout(detailTimer);
  $('drawingDetail').setAttribute('visibility','hidden');
  $('drawingDetail').removeAttribute('href');
  if(detailUrl){URL.revokeObjectURL(detailUrl);detailUrl=null;}
}
function scheduleDetail(){
  detailEpoch++;clearTimeout(detailTimer);
  detailTimer=setTimeout(refreshDetail,180);
}
async function refreshDetail(){
  if(detailBusy){detailTimer=setTimeout(refreshDetail,180);return;}
  const file=state.file,page=file?.metadata.pages[state.page];
  if(!page||file.kind!=='pdf'||file.status!=='ready')return;
  const transform=$('plan').getScreenCTM();if(!transform)return;
  const scale=Math.min(12,transform.a*state.baseW/page.width*Math.min(2,window.devicePixelRatio||1));
  if(scale<=Math.min(2,3600/Math.max(page.width,page.height))*1.15){
    $('drawingDetail').setAttribute('visibility','hidden');return;
  }
  const v=state.view,x=Math.max(0,v.x/state.baseW),y=Math.max(0,v.y/state.baseH);
  const right=Math.min(1,(v.x+v.w)/state.baseW),bottom=Math.min(1,(v.y+v.h)/state.baseH);
  if(right<=x||bottom<=y)return;
  const epoch=detailEpoch,params=new URLSearchParams({x,y,width:right-x,height:bottom-y,scale});
  detailBusy=true;
  try{
    const response=await fetch(`/api/v1/files/${file.id}/pages/${state.page}/detail?${params}`);
    if(!response.ok)throw new Error('Não foi possível carregar o detalhe.');
    const bounds=response.headers.get('X-Bauen-Bounds').split(',').map(Number);
    const blob=await response.blob();if(epoch!==detailEpoch)return;
    const url=URL.createObjectURL(blob),preview=new Image();
    try{preview.src=url;await preview.decode();}catch(e){URL.revokeObjectURL(url);throw e;}
    if(epoch!==detailEpoch){URL.revokeObjectURL(url);return;}
    const layer=$('drawingDetail');
    ['x','y','width','height'].forEach((key,i)=>layer.setAttribute(key,bounds[i]*(i%2?state.baseH:state.baseW)));
    layer.setAttribute('preserveAspectRatio','none');layer.setAttribute('href',url);layer.setAttribute('visibility','visible');
    if(detailUrl)URL.revokeObjectURL(detailUrl);detailUrl=url;
  }catch(error){if(epoch===detailEpoch)toast('Detalhe indisponível; a prévia continua visível.');}
  finally{detailBusy=false;}
}

}
