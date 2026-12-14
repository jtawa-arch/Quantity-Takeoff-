import { $, state, ns, statusNames, statusTone, esc, icon, count, percent, settings, disciplines, equipmentName } from './context.js';
import {register,useActions} from './registry.js';
const {api,applyView,enqueue,hasManualWrites,modal,recordEdit,renderZones,saveSettings,setReviewCollapsed,showReviewTab,syncManualUI,toast}=useActions(["api", "applyView", "enqueue", "hasManualWrites", "modal", "recordEdit", "renderZones", "saveSettings", "setReviewCollapsed", "showReviewTab", "syncManualUI", "toast"]);
export function initialize(){
const markerPrefs={style:localStorage.getItem('bauen-marker-style')||'ring',size:Number(localStorage.getItem('bauen-marker-size'))||5,labels:localStorage.getItem('bauen-marker-labels')||'selected'};
if(!['ring','solid','dot'].includes(markerPrefs.style))markerPrefs.style='ring';if(![5,8,12].includes(markerPrefs.size))markerPrefs.size=8;if(!['selected','none','zoom'].includes(markerPrefs.labels))markerPrefs.labels='selected';
for(const [id,key] of [['markerStyle','style'],['markerSize','size'],['markerLabels','labels']]){$(id).value=String(markerPrefs[key]);$(id).onchange=()=>{markerPrefs[key]=key==='size'?Number($(id).value):$(id).value;localStorage.setItem('bauen-marker-'+key,String(markerPrefs[key]));renderMarkers();};}
register({category,changeMarks,renderMarkers,renderRows,renderSummary,visibleMarks});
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
function origin(m){return (origins[m.source]||'Marcação manual')+(m.attrs?.score?` · ${percent(m.attrs.score)}% de ${m.source==='pdf-text'?'confiança':'semelhança'}`:'');}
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
 modal(`Confirmar todos acima de ${limit}%`,`<p><b>${count(ids.length,'ocorrência pendente','ocorrências pendentes')}</b> desta página, com ${limit}% ou mais de semelhança, ${ids.length===1?'passa':'passam'} a contar no quantitativo.</p>${apart?`<p>${count(apart,'divergente continua pendente','divergentes continuam pendentes')}.</p>`:''}<p class="muted">Confira antes se não há símbolos de legenda ou de detalhe entre elas. Ctrl+Z desfaz.</p>`,async()=>{await changeMarks(ids,{status:'confirmed'});},`Confirmar ${ids.length.toLocaleString('pt-BR')}`);
};

// The list works like a file list: a click or an arrow picks one item, Ctrl adds or removes it
// and Shift takes the interval that starts at the last item picked.
let current=null,anchor=null,base=[],seen='',shownRow=null,spot=null;
const selectionKey=()=>[...state.selected].join();
function pick(id,{shift=false,toggle=false}={}){
 const ids=visibleMarks().map(m=>m.id),to=ids.indexOf(id),from=ids.indexOf(anchor);
 if(to<0)return;
 if(shift&&from>=0)state.selected=new Set([...base,...ids.slice(Math.min(from,to),Math.max(from,to)+1)]);
 else{
  if(!toggle)state.selected=new Set([id]);
  else if(!state.selected.delete(id))state.selected.add(id);
  anchor=id;base=[...state.selected];
 }
 current=id;spot=state.selected.has(id)?id:null;seen=selectionKey();renderRows();renderMarkers();
}
// Centres the plan on an item. Without zoom, only when the item is out of sight.
function show(mark,zoom){
 const v=state.view,x=mark.x*state.baseW,y=mark.y*state.baseH;
 if(!zoom&&x>v.x&&x<v.x+v.w&&y>v.y&&y<v.y+v.h)return;
 const w=zoom?Math.min(v.w,180):v.w,h=w*$('viewer').clientHeight/$('viewer').clientWidth;
 state.view={x:x-w/2,y:y-h/2,w,h};applyView();
}
function step(delta,shift){
 const rows=visibleMarks(),at=rows.findIndex(m=>m.id===current);if(!rows.length)return;
 const next=rows[at<0?(delta>0?0:rows.length-1):Math.max(0,Math.min(rows.length-1,at+delta))];
 pick(next.id,{shift});show(next);
}
function locate(id){const mark=state.marks.find(m=>m.id===id);current=spot=id;renderRows();show(mark,true);renderMarkers();}

// Second line of an item: what it has besides the equipment and the state.
function details(m){
 const text={matched:'símbolo + texto',text_only:'somente texto'}[m.attrs?.nomenclature_validation?.outcome];
 // With a single discipline, neither its name nor a layer called like it adds anything.
 const [only,more]=disciplines(),discipline=more&&category(m)?.discipline,layer=more||m.layer!==only?m.layer:'';
 return [discipline,m.block,layer,origin(m),text,m.note].filter(Boolean).join(' · ');
}
function renderRows(){
 syncManualUI();
 const rows=visibleMarks(),selected=state.selected;
 if(selectionKey()!==seen){ // Changed on the plan, by "select all" or after an action.
  seen=selectionKey();spot=null;
  if(selected.size){
   if(!selected.has(current))current=rows.find(m=>selected.has(m.id))?.id||null;
   showReviewTab(false);setReviewCollapsed(false);
  }
  anchor=current;base=[...selected];
 }
 const at=rows.findIndex(m=>m.id===current);if(at<0)current=null;
 // The current item can be beyond the 200 items shown at first.
 if(at>=state.limit)state.limit=Math.ceil((at+1)/200)*200;
 const rendered=rows.slice(0,state.limit);
 $('visibleCount').textContent=rows.length;
 $('rows').innerHTML=rendered.map(m=>{
  const on=selected.has(m.id),name=[m.attrs?.nomenclature_validation?.code,category(m)?.name||'Classificar equipamento'].filter(Boolean).join(' · ');
  const badges=`${divergent(m)?'<span class="badge danger" title="Símbolo e texto indicam equipamentos diferentes">Divergente</span>':''}<span class="badge ${statusTone[m.status]}">${statusNames[m.status]}</span>`;
  return `<tr id="row-${m.id}" data-row="${m.id}" class="${on?'selected':''}${m.id===current?' current':''}" aria-selected="${on}"><td><input type="checkbox" data-check="${m.id}" tabindex="-1" ${on?'checked':''} aria-label="Selecionar ${esc(name)}"></td><td title="${esc(name)}">${esc(name)}</td><td>${badges}</td><td><button type="button" class="icon-btn" data-focus="${m.id}" tabindex="-1" title="Localizar na planta" aria-label="Localizar na planta">${icon('locate-fixed')}</button></td><td title="${esc([details(m),evidence(m)].filter(Boolean).join('\n'))}">${esc(details(m))}</td></tr>`;
 }).join('');
 $('tableEmpty').hidden=!!rows.length;renderConfidence(rows);
 $('selectAll').checked=rows.length>0&&rows.every(m=>selected.has(m.id));
 $('selectAll').indeterminate=rows.some(m=>selected.has(m.id))&&!$('selectAll').checked;
 $('tableFoot').textContent=`${Math.min(state.limit,rows.length)} de ${rows.length} ocorrências nesta página`;
 $('moreRows').hidden=rows.length<=state.limit;
 $('batchActions').hidden=!selected.size;
 $('selectionCount').innerHTML=`${selected.size.toLocaleString('pt-BR')}<span> ${selected.size===1?'selecionado':'selecionados'}</span>`;
 if(current)$('occurrences').setAttribute('aria-activedescendant','row-'+current);else $('occurrences').removeAttribute('aria-activedescendant');
 if(current!==shownRow){shownRow=current;$('row-'+current)?.scrollIntoView({block:'nearest'});}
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
 const visible=visibleMarks(),layout=BauenMarkers.plan(visible,state.selected,state.view,state.baseW,state.baseH,radius*1.5);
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
 // Ring around the item located from the list.
 const located=spot&&visible.find(m=>m.id===spot);
 if(located){const ring=document.createElementNS(ns,'circle');for(const [key,value] of Object.entries({cx:located.x*state.baseW,cy:located.y*state.baseH,r:radius*2.6,class:'spot'}))ring.setAttribute(key,value);fragment.append(ring);}
 group.append(fragment);
}

for(const id of ['search','statusFilter','layerFilter'])$(id).addEventListener(id==='search'?'input':'change',()=>{state.selected.clear();state.limit=200;renderRows();renderMarkers();});
$('selectAll').onchange=e=>{visibleMarks().forEach(m=>e.target.checked?state.selected.add(m.id):state.selected.delete(m.id));renderRows();renderMarkers();};
$('moreRows').onclick=()=>{state.limit+=200;renderRows();};$('showMarks').onchange=renderMarkers;
const backToList=()=>$('occurrences').focus({preventScroll:true});
$('clearBtn').onclick=()=>{const inside=$('occurrencesPane').contains(document.activeElement);state.selected.clear();spot=null;renderRows();renderMarkers();if(inside)backToList();};
$('rows').onmousedown=e=>{if(e.shiftKey)e.preventDefault();}; // Shift + click takes items, not text.
$('rows').onclick=e=>{
 const id=e.target.closest('[data-row]')?.dataset.row;if(!id)return;
 if(e.target.closest('[data-focus]'))locate(id);
 else pick(id,{shift:e.shiftKey,toggle:e.ctrlKey||e.metaKey||e.target.matches('[data-check]')});
 backToList();
};
// With the list in focus, C confirms instead of starting a manual count.
$('occurrences').onkeydown=e=>{
 if(e.ctrlKey||e.metaKey||e.altKey)return;
 const key=e.key.length===1?e.key.toLowerCase():e.key;
 if(key==='ArrowDown'||key==='ArrowUp')step(key==='ArrowDown'?1:-1,e.shiftKey);
 else if(key===' '&&current)pick(current,{toggle:true});
 else if(key==='Enter'&&current)locate(current);
 else if(key==='c'||key==='Delete'){if(!e.repeat)decide({status:key==='c'?'confirmed':'rejected'},true);}
 else if(key==='Escape'&&state.selected.size)$('clearBtn').click();
 else return;
 e.preventDefault();e.stopPropagation();
};

// Shows a change at once and saves it in the queue of writes, so a quick sequence of keys never waits.
// Resolves with how many marks changed; Ctrl+Z undoes them together.
async function changeMarks(ids,updates){
 const file=state.file.id,wanted=new Set(ids),keys=Object.keys(updates);
 const rows=state.marks.filter(m=>wanted.has(m.id)&&keys.some(key=>m[key]!==updates[key]));
 if(!rows.length)return 0;
 const items=rows.map(m=>({id:m.id,page:m.page,before:Object.fromEntries(keys.map(key=>[key,m[key]])),after:{...updates}}));
 const redraw=()=>{
  // What leaves the list with the change leaves the selection too.
  const listed=new Set(visibleMarks().map(m=>m.id));
  state.selected=new Set([...state.selected].filter(id=>listed.has(id)));
  renderRows();renderMarkers();
 };
 for(const m of rows)Object.assign(m,updates);
 redraw();
 try{
  await enqueue(async()=>{
   // The sheet may have been read again since the change.
   const loaded=new Map(state.marks.map(m=>[m.id,m])),marks=rows.map(m=>loaded.get(m.id)||m);
   try{
    await api('/marks',{method:'PATCH',body:JSON.stringify({changes:marks.map(m=>({id:m.id,version:m.version})),updates})});
    for(const m of marks)Object.assign(m,updates,{version:m.version+1});
    recordEdit(file,{items,label:'alteração de marcações'});
    if(marks.some((m,i)=>m!==rows[i]))redraw();
   }catch(error){
    // Not saved: the marks go back to what they were, selected so they can be found.
    marks.forEach((m,i)=>Object.assign(m,items[i].before));
    if(/outra aba/.test(error.message))state.marks=await api(`/files/${file}/marks`).catch(()=>state.marks);
    state.selected=new Set(items.map(item=>item.id));redraw();
    throw error;
   }
  });
 }catch(error){$('saveStatus').textContent='Alteração não salva';throw error;}
 if(!hasManualWrites())await renderSummary();
 return rows.length;
}
// Applies a change to the selection. From the keyboard, the next item takes the place of one that left the list.
const outcomes={confirmed:['ocorrência confirmada','ocorrências confirmadas'],rejected:['ocorrência excluída da contagem','ocorrências excluídas da contagem'],pending:['ocorrência reaberta','ocorrências reabertas']};
async function decide(updates,advance=false){
 if(state.busy)return;
 if(!state.selected.size){toast('Selecione uma ocorrência na lista.');return;}
 const at=visibleMarks().findIndex(m=>state.selected.has(m.id)),saved=changeMarks([...state.selected],updates),left=visibleMarks();
 if(advance&&!state.selected.size&&left.length){const next=left[Math.min(Math.max(at,0),left.length-1)];pick(next.id);show(next);}
 if(document.activeElement===document.body||$('batchActions').contains(document.activeElement))backToList();
 try{
  const changed=await saved;
  toast(changed?`${count(changed,...(outcomes[updates.status]||['ocorrência alterada','ocorrências alteradas']))}. Ctrl+Z desfaz.`:'Nada mudou: a seleção já estava assim.');
 }catch(error){toast(error.message);}
}
$('confirmBtn').onclick=()=>decide({status:'confirmed'});$('rejectBtn').onclick=()=>decide({status:'rejected'});
$('pendingBtn').onclick=()=>decide({status:'pending'});$('classifyBtn').onclick=()=>decide({category_id:$('category').value});
$('noteBtn').onclick=()=>{const selected=state.marks.filter(m=>state.selected.has(m.id));modal('Observação da seleção',`<label>Observação<textarea id="noteText" rows="4" maxlength="2000">${esc(selected.length===1?selected[0].note:'')}</textarea></label><p class="muted">Será aplicada a ${count(selected.length,'ocorrência selecionada','ocorrências selecionadas')}.</p>`,async()=>{await changeMarks([...state.selected],{note:$('noteText').value});});};
$('detailsBtn').onclick=()=>{const mark=state.marks.find(m=>state.selected.has(m.id));modal('Detalhes da ocorrência',`<p><b>${esc(category(mark)?.name||'Sem classificação')}</b> <span class="badge ${statusTone[mark.status]}">${statusNames[mark.status]}</span></p><p>Bloco: ${esc(mark.block||'—')}<br>Layer: ${esc(mark.layer||'—')}<br>Origem: ${esc(origin(mark))}${evidence(mark)?'<br>'+esc(evidence(mark)):''}</p><h3>Atributos e coordenadas</h3><pre>${esc(JSON.stringify(mark.attrs,null,2))}</pre><p>${esc(mark.note)}</p>`);};
$('batchMenu').addEventListener('beforetoggle',()=>{
 $('detailsBtn').disabled=state.selected.size!==1;
 $('classifyBtn').title='Trocar para '+(state.catalog.find(c=>c.id===$('category').value)?.name||'o equipamento ativo');
});
}
