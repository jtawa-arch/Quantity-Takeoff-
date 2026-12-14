import { $, state, ns, statusNames, statusTone, esc, icon, count, percent, settings, disciplines, equipmentName } from './context.js';
import {register,useActions} from './registry.js';
const {api,applyView,awaitManualWrites,modal,recordEdit,renderZones,run,saveSettings,setReviewCollapsed,showReviewTab,syncManualUI,toast}=useActions(["api", "applyView", "awaitManualWrites", "modal", "recordEdit", "renderZones", "run", "saveSettings", "setReviewCollapsed", "showReviewTab", "syncManualUI", "toast"]);
export function initialize(){
const markerPrefs={style:localStorage.getItem('bauen-marker-style')||'ring',size:Number(localStorage.getItem('bauen-marker-size'))||5,labels:localStorage.getItem('bauen-marker-labels')||'selected'};
if(!['ring','solid','dot'].includes(markerPrefs.style))markerPrefs.style='ring';if(![5,8,12].includes(markerPrefs.size))markerPrefs.size=8;if(!['selected','none','zoom'].includes(markerPrefs.labels))markerPrefs.labels='selected';
for(const [id,key] of [['markerStyle','style'],['markerSize','size'],['markerLabels','labels']]){$(id).value=String(markerPrefs[key]);$(id).onchange=()=>{markerPrefs[key]=key==='size'?Number($(id).value):$(id).value;localStorage.setItem('bauen-marker-'+key,String(markerPrefs[key]));renderMarkers();};}
register({category,changeSelected,focusMark,renderMarkers,renderRows,renderSummary,visibleMarks});
// One table body per discipline. A single discipline heads the table; with more, each has a subtotal row.
async function renderSummary(){
 if(!state.project)return;
 const {items,out_of_scope:hidden}=await api(`/projects/${state.project}/quantities`),rows=items.filter(r=>r.confirmed||r.pending);
 const note=hidden?`<p class="scope">${hidden.toLocaleString('pt-BR')} ${hidden===1?'marcação de outra disciplina continua guardada':'marcações de outras disciplinas continuam guardadas'}, fora desta tela.</p>`:'';
 const total=list=>({confirmed:list.reduce((n,r)=>n+r.confirmed,0),pending:list.reduce((n,r)=>n+r.pending,0)});
 const cells=r=>`<td class="num${r.confirmed?'':' zero'}">${r.confirmed.toLocaleString('pt-BR')}</td><td class="num ${r.pending?'pending':'zero'}">${r.pending.toLocaleString('pt-BR')}</td>`;
 const project=total(rows);$('confirmedCount').textContent=project.confirmed;$('pendingCount').textContent=project.pending;
 if(!rows.length){$('summary').innerHTML='<p class="table-empty">Nenhum item contado neste projeto. Use Marcar, acima da planta, ou faça uma busca automática.</p>'+note;return;}
 const groups=new Map();for(const r of rows)groups.set(r.discipline,[...(groups.get(r.discipline)||[]),r]);
 const names=disciplines(),single=names.length===1;
 const parent=(name,list)=>`<tr><th scope="rowgroup">${esc(name)}</th>${cells(total(list))}</tr>`;
 const equipment=r=>`<tr><td><span class="item"><i class="dot" style="background:${esc(r.color)}"></i>${esc(r.name)}</span></td>${cells(r)}</tr>`;
 // Items still without a category have no discipline; they close the list in a single row.
 const body=[...groups].sort(([a],[b])=>!a-!b).map(([discipline,list])=>`<tbody>${discipline?(single?'':parent(discipline,list))+list.map(equipment).join(''):parent('Sem classificação',list)}</tbody>`).join('');
 $('summary').innerHTML=`<table class="quantities"><thead><tr><th>${esc(single?names[0]:'Equipamento')}</th><th class="num" title="Confirmados">Conf.</th><th class="num" title="Pendentes">Pend.</th></tr></thead>${body}<tfoot><tr><th>Total do projeto</th>${cells(project)}</tr></tfoot></table>${note}`;
}
function category(mark){return state.catalog.find(c=>c.id===mark.category_id);}
function visibleMarks(){const search=$('search').value.toLocaleLowerCase('pt-BR'),status=$('statusFilter').value,layer=$('layerFilter').value;return state.marks.filter(m=>{if(m.page!==state.page||(status!=='all'&&m.status!==status)||(layer&&m.layer!==layer))return false;if(!search)return true;const c=category(m);return [m.block,m.layer,m.note,c&&equipmentName(c),JSON.stringify(m.attrs)].join(' ').toLocaleLowerCase('pt-BR').includes(search);});}
// Where an occurrence came from and how much it resembles the sample.
const origins={cad:'Bloco CAD','pdf-text':'Identificação por texto','pdf-auto':'Busca automática'};
function origin(m){return (origins[m.source]||'Marcação manual')+(m.attrs?.score?` · ${m.source==='pdf-text'?'confiança':'semelhança'} ${percent(m.attrs.score)}%`:'');}
function evidence(m){
 const a=m.attrs||{};
 if(!a.score||a.coverage===undefined)return '';
 return `Giro de ${Math.round(a.angle||0)}° · escala ${(a.scale||1).toLocaleString('pt-BR',{maximumFractionDigits:2})} · ${percent(a.coverage)}% dos traços da amostra estão no local · ${percent(a.precision)}% dos traços do local são da amostra`;
}
const divergent=m=>m.attrs?.nomenclature_validation?.outcome==='conflict';

// Pending findings on this list at or above the project's threshold.
let thresholdProject=null;
function aboveThreshold(){const limit=Number($('confidence').value);return visibleMarks().filter(m=>m.status==='pending'&&m.category_id&&m.attrs?.score&&percent(m.attrs.score)>=limit&&!divergent(m));}
function renderConfidence(rows){
 if(thresholdProject!==state.project){thresholdProject=state.project;$('confidence').value=percent(settings().threshold);}
 const scored=rows.some(m=>m.status==='pending'&&m.attrs?.score);
 $('confidenceBar').hidden=!scored;if(!scored)return;
 const total=aboveThreshold().length;$('confirmAbove').textContent=`Confirmar ${total.toLocaleString('pt-BR')}`;$('confirmAbove').disabled=!total;
}
$('confidence').oninput=()=>renderConfidence(visibleMarks());
$('confidence').onchange=()=>{
 const field=$('confidence'),value=Math.round(Number(field.value));
 field.value=value>=65&&value<=100?value:percent(settings().threshold);
 renderConfidence(visibleMarks());saveSettings({threshold:Number(field.value)/100}).catch(e=>toast(e.message));
};
$('confirmAbove').onclick=()=>{
 const ids=aboveThreshold().map(m=>m.id),limit=$('confidence').value,apart=visibleMarks().filter(m=>m.status==='pending'&&divergent(m)).length;
 modal(`Confirmar todos acima de ${limit}%`,`<p><b>${count(ids.length,'ocorrência pendente','ocorrências pendentes')}</b> desta página, com ${limit}% ou mais de semelhança, ${ids.length===1?'passa':'passam'} a contar no quantitativo.</p>${apart?`<p>${count(apart,'divergente continua pendente','divergentes continuam pendentes')}.</p>`:''}<p class="muted">Confira antes se não há símbolos de legenda ou de detalhe entre elas. Ctrl+Z desfaz.</p>`,()=>changeMarks(ids,{status:'confirmed'}),`Confirmar ${ids.length.toLocaleString('pt-BR')}`);
};

let reviewSelectionKey='',reviewAnchorId=null;
function renderRows(preferredAnchor=null){
 syncManualUI();
 // Keep the original controls (and their handlers) while rebuilding the list.
 const actions=$('batchActions'),focused=document.activeElement;
 const focusCheck=focused?.dataset?.check,focusAction=actions.contains(focused)?focused.id:null;
 $('selectionActionsHome').append(actions);
 const rows=visibleMarks(),selected=state.selected;
 $('visibleCount').textContent=rows.length;
 $('selectionCount').textContent=selected.size===1?'1 equipamento selecionado':`${selected.size} equipamentos selecionados`;
 actions.hidden=!selected.size;
 const selectionKey=JSON.stringify([...selected]),selectionChanged=selectionKey!==reviewSelectionKey;
 reviewSelectionKey=selectionKey;
 let rendered=rows.slice(0,state.limit);
 // A canvas selection can refer to a row beyond the current 200-item page.
 if(selected.size&&!rendered.some(m=>selected.has(m.id))){
  const index=rows.findIndex(m=>selected.has(m.id));
  if(index>=0){state.limit=Math.max(state.limit,Math.ceil((index+1)/200)*200);rendered=rows.slice(0,state.limit);}
 }
 $('rows').innerHTML=rendered.map(m=>{
  const c=category(m),validation=m.attrs?.nomenclature_validation;
  const text={matched:'símbolo + texto',text_only:'somente texto'}[validation?.outcome];
  const name=c?.name||'Classificar equipamento',join=parts=>esc(parts.filter(Boolean).join(' · '));
  const badges=`<span class="badge ${statusTone[m.status]}">${statusNames[m.status]}</span>${divergent(m)?'<span class="badge danger" title="Símbolo e texto indicam equipamentos diferentes">Divergente</span>':''}`;
  return `<tr class="${selected.has(m.id)?'selected':''}"><td><input type="checkbox" data-check="${m.id}" ${selected.has(m.id)?'checked':''} aria-label="Selecionar ${esc(c?.name||m.block||'ocorrência')}"></td><td>${join([validation?.code,name])}<small>${join([disciplines().length>1&&c?.discipline,m.block||m.note])}</small></td><td title="${esc(evidence(m))}">${join([m.layer,origin(m),text])}</td><td class="num">${m.page+1}</td><td>${badges}</td><td><button type="button" class="icon-btn" data-focus="${m.id}" title="Localizar e inspecionar" aria-label="Localizar e inspecionar">${icon('locate-fixed')}</button></td></tr>`;
 }).join('');
 $('tableEmpty').hidden=!!rows.length;renderConfidence(rows);
 $('selectAll').checked=rows.length>0&&rows.every(m=>selected.has(m.id));
 $('selectAll').indeterminate=rows.some(m=>selected.has(m.id))&&!$('selectAll').checked;
 $('tableFoot').textContent=`${Math.min(state.limit,rows.length)} de ${rows.length} ocorrências nesta página`;
 $('moreRows').hidden=rows.length<=state.limit;
 ['classifyBtn','confirmBtn','rejectBtn','pendingBtn','noteBtn','clearBtn'].forEach(id=>$(id).disabled=!selected.size);
 $('rows').querySelectorAll('[data-check]').forEach(el=>el.onchange=()=>{el.checked?selected.add(el.dataset.check):selected.delete(el.dataset.check);renderRows();renderMarkers();});
 $('rows').querySelectorAll('[data-focus]').forEach(el=>el.onclick=()=>focusMark(state.marks.find(m=>m.id===el.dataset.focus)));
 const checks=[...$('rows').querySelectorAll('[data-check]')];
 const selectedChecks=new Map(checks.filter(el=>selected.has(el.dataset.check)).map(el=>[el.dataset.check,el]));
 const anchor=selectedChecks.get(preferredAnchor)||(!selectionChanged&&selectedChecks.get(reviewAnchorId))||[...selected].reverse().map(id=>selectedChecks.get(id)).find(Boolean);
 reviewAnchorId=anchor?.dataset.check||null;
 if(selected.size){
  if(anchor){
   const row=document.createElement('tr'),cell=document.createElement('td');
   row.className='selection-actions-row';cell.colSpan=6;cell.append(actions);row.append(cell);
   anchor.closest('tr').after(row);
  }else{
   // A status action can hide every selected row under the active filter.
   // Keep the selection manageable until it is explicitly cleared.
   $('tableEmpty').after(actions);
  }
  if(selectionChanged){showReviewTab(false);setReviewCollapsed(false);}
 }
 if(focusCheck)checks.find(el=>el.dataset.check===focusCheck)?.focus({preventScroll:true});
 if(focusAction){if(selected.size)$(focusAction).focus({preventScroll:true});else $('selectAll').focus({preventScroll:true});}
 if(selectionChanged&&selected.size)requestAnimationFrame(()=>{
  if(!actions.hidden&&!$('occurrencesPane').hidden)actions.scrollIntoView({block:'nearest'});
 });
}
function renderMarkers(){
 if(typeof renderZones==='function')renderZones();
 const group=$('markers'),notice=$('markerStatus');group.replaceChildren();$('foundMarkers').replaceChildren();notice.hidden=true;
 if(!$('showMarks').checked)return;
 const matrix=$('plan').getScreenCTM(),scale=matrix?Math.hypot(matrix.a,matrix.b)||1:1;
 const radius=markerPrefs.size/scale;
 // Findings of a search still in progress: only shown, not saved yet.
 if(state.found?.file===state.file?.id&&state.found?.page===state.page){
  const v=state.view,seen=state.found.points.map(([x,y])=>[x*state.baseW,y*state.baseH]).filter(([x,y])=>x>=v.x&&x<=v.x+v.w&&y>=v.y&&y<=v.y+v.h);
  $('foundMarkers').append(...seen.slice(0,1000).map(([x,y])=>{const dot=document.createElementNS(ns,'circle');dot.setAttribute('cx',x);dot.setAttribute('cy',y);dot.setAttribute('r',radius);return dot;}));
 }
 const layout=BauenMarkers.plan(visibleMarks(),state.selected,state.view,state.baseW,state.baseH,radius*1.5);
 if(layout.omitted){
  notice.textContent=`${layout.rows.length} de ${layout.total} marcações nesta área · ${layout.pending} pendente(s) exibido(s). Amplie para ver as demais.`;
  notice.hidden=false;
 }
 const fragment=document.createDocumentFragment();
 for(const mark of layout.rows){
  const c=category(mark),selected=state.selected.has(mark.id);
  const g=document.createElementNS(ns,'g');g.dataset.id=mark.id;
  const circle=document.createElementNS(ns,'circle');const color=mark.status==='rejected'?'#888':c?.color||'#dd9717';const pending=mark.status==='pending';
  circle.setAttribute('cx',mark.x*state.baseW);circle.setAttribute('cy',mark.y*state.baseH);
  const sizePt=mark.attrs?.symbol_anchor?.size_pt||mark.attrs?.agent_validation?.size_pt;
  const sheet=state.file?.metadata?.pages?.[state.page];
  const tracedRadius=sizePt&&sheet?Math.max(1.35/scale,Math.min(radius,sizePt*state.baseW/(2*sheet.width))):radius;
  circle.setAttribute('r',selected?radius*1.25:markerPrefs.style==='dot'&&!pending?tracedRadius*.6:tracedRadius);
  circle.setAttribute('fill',color);
  circle.setAttribute('fill-opacity',mark.status==='rejected'?'.12':markerPrefs.style==='ring'?'.15':'.75');
  circle.setAttribute('stroke',selected?'#111':pending?'#d97706':markerPrefs.style==='ring'?color:'#fff');
  circle.setAttribute('stroke-width',selected?'3':'1.5');
  circle.setAttribute('vector-effect','non-scaling-stroke');
  if(mark.status==='pending')circle.setAttribute('stroke-dasharray','3 2');
  g.append(circle);
  if(mark.status==='rejected'){const x=mark.x*state.baseW,y=mark.y*state.baseH,r=radius*.7,line=document.createElementNS(ns,'path');line.setAttribute('d',`M${x-r} ${y-r}L${x+r} ${y+r}M${x+r} ${y-r}L${x-r} ${y+r}`);line.setAttribute('stroke','#666');line.setAttribute('stroke-width','2');line.setAttribute('vector-effect','non-scaling-stroke');line.setAttribute('pointer-events','none');g.append(line);}
  if(markerPrefs.labels!=='none'&&(selected||(markerPrefs.labels==='zoom'&&state.baseW/state.view.w>=3&&layout.rows.length<=200))){const label=document.createElementNS(ns,'text');label.setAttribute('x',mark.x*state.baseW+radius*1.6);label.setAttribute('y',mark.y*state.baseH+3/scale);label.setAttribute('font-size',11/scale);label.setAttribute('fill','#172334');label.setAttribute('stroke','#fff');label.setAttribute('stroke-width',3/scale);label.setAttribute('paint-order','stroke');label.setAttribute('pointer-events','none');label.textContent=String(c?.name||mark.block||'Sem classificação').slice(0,42);g.append(label);}
  const title=document.createElementNS(ns,'title');
  title.textContent=`${c?.name||mark.block||'Sem classificação'} · ${statusNames[mark.status]}`;
  g.append(title);fragment.append(g);
 }
 group.append(fragment);
}

for(const id of ['search','statusFilter','layerFilter'])$(id).addEventListener(id==='search'?'input':'change',()=>{state.selected.clear();state.limit=200;renderRows();renderMarkers();});
$('selectAll').onchange=e=>{const rows=visibleMarks();rows.forEach(m=>e.target.checked?state.selected.add(m.id):state.selected.delete(m.id));renderRows(rows[0]?.id);renderMarkers();};
$('clearBtn').onclick=()=>{state.selected.clear();renderRows();renderMarkers();};$('moreRows').onclick=()=>{state.limit+=200;renderRows();};$('showMarks').onchange=renderMarkers;
function changeSelected(updates){return changeMarks([...state.selected],updates);}
async function changeMarks(ids,updates){
 await awaitManualWrites();
 const file=state.file.id,wanted=new Set(ids);
 const rows=state.marks.filter(m=>wanted.has(m.id));
 const items=rows.map(m=>({id:m.id,page:m.page,before:Object.fromEntries(Object.keys(updates).map(k=>[k,m[k]])),after:{...updates}})).filter(m=>JSON.stringify(m.before)!==JSON.stringify(m.after));
 if(!items.length)return;
 $('saveStatus').textContent='Salvando…';
 try{
  await api('/marks',{method:'PATCH',body:JSON.stringify({changes:rows.map(m=>({id:m.id,version:m.version})),updates})});
  recordEdit(file,{items,label:'alteração de marcações'});
  state.marks=await api(`/files/${file}/marks`);renderRows();renderMarkers();await renderSummary();$('saveStatus').textContent='Tudo salvo';
 }catch(e){$('saveStatus').textContent='Alteração não salva';if(/outra aba/.test(e.message)){state.marks=await api(`/files/${file}/marks`);renderRows();renderMarkers();}throw e;}
}

$('classifyBtn').onclick=()=>run(()=>changeSelected({category_id:$('category').value}),'Classificando seleção…');
$('confirmBtn').onclick=()=>{const count=state.selected.size;modal('Confirmar levantamento',`<p>Confirmar <strong>${count} ocorrência(s)</strong> selecionada(s)?</p><p>Confira se os pontos pertencem à área da planta e representam equipamentos. Exclua símbolos da legenda, detalhes repetidos e componentes de conjuntos contados como unidade.</p>`,async()=>{await changeSelected({status:'confirmed'});},'Confirmar seleção');};
$('rejectBtn').onclick=()=>run(()=>changeSelected({status:'rejected'}));$('pendingBtn').onclick=()=>run(()=>changeSelected({status:'pending'}));
$('noteBtn').onclick=()=>{const selected=state.marks.filter(m=>state.selected.has(m.id));modal('Observação da seleção',`<label>Observação<textarea id="noteText" rows="4" maxlength="2000">${esc(selected.length===1?selected[0].note:'')}</textarea></label><p class="muted">Será aplicada às ${selected.length} ocorrências selecionadas.</p>`,()=>changeSelected({note:$('noteText').value}));};
function focusMark(mark){state.selected=new Set([mark.id]);const width=180,height=width*$('viewer').clientHeight/$('viewer').clientWidth;state.view={x:mark.x*state.baseW-width/2,y:mark.y*state.baseH-height/2,w:width,h:height};applyView();renderRows();modal('Detalhes da ocorrência',`<p><b>${esc(category(mark)?.name||'Sem classificação')}</b> <span class="badge ${statusTone[mark.status]}">${statusNames[mark.status]}</span></p><p>Bloco: ${esc(mark.block||'—')}<br>Layer: ${esc(mark.layer||'—')}<br>Origem: ${esc(origin(mark))}${evidence(mark)?'<br>'+esc(evidence(mark)):''}</p><h3>Atributos e coordenadas</h3><pre>${esc(JSON.stringify(mark.attrs,null,2))}</pre><p>${esc(mark.note)}</p>`);}

}
