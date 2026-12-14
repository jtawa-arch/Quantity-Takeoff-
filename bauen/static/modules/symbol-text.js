import { $, state, esc, disciplines, equipmentOptions } from './context.js';
import {register,useActions} from './registry.js';
const {activeCategory,api,applyView,checkLabels,currentSearchRegion,later,loadFile,modal,renderMarkers,renderRows,requestPlant,run,taskRequest,textRuleList,toast}=useActions(["activeCategory", "api", "applyView", "checkLabels", "currentSearchRegion", "later", "loadFile", "modal", "renderMarkers", "renderRows", "requestPlant", "run", "taskRequest", "textRuleList", "toast"]);
export function initialize(){
register({clearSymbolTextPreview,drawSymbolTextPreview,openSymbolText,showSymbolTextPreview});
'use strict';
let symbolTextJob=null,symbolCodeFilter='all',showUnlabeled=false;
$('symbolTextBtn').onclick=()=>run(openSymbolText,'Preparando leitura de símbolos e etiquetas…');
const symbolTextBar=document.createElement('div');symbolTextBar.id='symbolTextBar';symbolTextBar.className='symbol-text-bar';symbolTextBar.hidden=true;
symbolTextBar.innerHTML='<span id="symbolTextLabel"></span><button type="button" id="returnSymbolText">Voltar à prévia</button><button type="button" id="discardSymbolText">Descartar prévia</button>';
$('viewer').append(symbolTextBar);
$('returnSymbolText').onclick=showSymbolTextPreview;
$('discardSymbolText').onclick=clearSymbolTextPreview;
function clearSymbolTextPreview(){symbolTextJob=null;symbolCodeFilter='all';showUnlabeled=false;symbolTextBar.hidden=true;$('symbolTextPreview')?.remove();}
const TASKS={
 buscar:['Lê a etiqueta escrita junto de cada símbolo e cruza com o contorno mais próximo. Você confere uma prévia antes de gravar, e tudo entra como pendente. Áreas excluídas são ignoradas. Plantas grandes podem levar alguns minutos.','Buscar'],
 conferir:['Compara os pontos já marcados com as etiquetas ativas deste projeto, escritas ao lado deles. Você vê uma prévia antes de gravar. Etiqueta sem símbolo entra só como pendente. Sem escolher a área visível, a faixa da direita e a de baixo ficam de fora, porque costumam ter a legenda e o carimbo.','Conferir']
};
// Two uses of the same labels: finding symbols by one of them, and checking what is already marked.
async function openSymbolText(){
 if(state.file?.kind!=='pdf'||state.file.status!=='ready'){requestPlant(true);return;}
 const file=state.file,page=state.page,project=state.project,path=`/projects/${project}/nomenclature-rules`;
 let rules=await api(path);
 const known=rules.find(r=>r.category_id===activeCategory()?.id)||rules[0];
 // RJ-45 counting belongs to telecom labels; other disciplines only need label and equipment.
 const telecom=disciplines().includes('TELECOM');
 const ports=telecom?'<label>Família técnica<input id="textRuleFamily" maxlength="40" placeholder="Ex.: WIFI, RJ45"></label><label>RJ-45<select id="textRuleMode"><option value="fixed">Quantidade fixa</option><option value="suffix">Usar número final (TM#)</option></select></label><label>Quantidade fixa<input id="textRulePorts" type="number" min="0" max="96" value="0"></label>':'';
 modal('Símbolo + texto',`<label>O que fazer<select id="symbolTextTask"><option value="buscar">Achar os símbolos de uma etiqueta</option><option value="conferir">Conferir os pontos já marcados</option></select></label><p id="symbolTextHint" class="muted"></p><label>Etiqueta<input id="symbolTextPattern" maxlength="11" value="${esc(known?.pattern||'TM#')}" list="symbolTextRules"></label><datalist id="symbolTextRules"></datalist><p class="muted"># representa o número: TM# lê TM1, TM2, TM3… A etiqueta fica associada ao equipamento neste projeto.</p><label>Equipamento<select id="symbolTextCategory">${equipmentOptions(known?.category_id||activeCategory()?.id)}</select></label><div id="symbolTextRule">${ports}<button type="button" id="textRuleSave">Guardar etiqueta</button></div><details id="symbolTextLabels"><summary>Etiquetas deste projeto</summary><ul id="textRuleList"></ul></details><label>Cor das etiquetas<select id="symbolTextColor"><option value="magenta">Magenta / rosa</option><option value="gray">Preto / cinza</option></select></label><label class="checkline"><input id="symbolTextVisible" type="checkbox"> Analisar apenas a área visível</label><label id="symbolTextOcrLine" class="checkline"><input id="symbolTextOcr" type="checkbox" checked> Ler também textos desenhados ou escaneados (requer Tesseract instalado)</label>`,async()=>{
  const options={page,color:$('symbolTextColor').value,region:$('symbolTextVisible').checked?currentSearchRegion():null};
  if($('symbolTextTask').value==='conferir'){
   if(!rules.some(r=>r.active))throw Error('Guarde pelo menos uma etiqueta para conferir.');
   return checkLabels({...options,ocr:$('symbolTextOcr').checked?'auto':'off'});
  }
  const pattern=label(),rule=rules.find(r=>r.pattern===pattern);
  if(!pattern)throw Error('Escreva a etiqueta que deseja buscar.');
  if(!rule?.active||rule.category_id!==$('symbolTextCategory').value)await saveLabel();
  const preview=await taskRequest(`/files/${file.id}/symbol-text/preview`,{...options,pattern},'Lendo símbolos e etiquetas');
  clearSymbolTextPreview();symbolTextJob={file,page,preview};
  drawSymbolTextPreview();if(state.file?.id===file.id&&state.page===page&&!$('dialog').open)later(showSymbolTextPreview);else toast('Leitura concluída. Use Ver resultado para conferir.');
 },'Buscar');
 const label=()=>$('symbolTextPattern').value.trim().toUpperCase();
 async function saveLabel(extra={}){
  const category=state.catalog.find(c=>c.id===$('symbolTextCategory').value);
  await api(path,{method:'POST',body:JSON.stringify({pattern:label(),category_id:category?.id,family:category?.discipline,...extra})});
 }
 function paintLabels(){
  $('symbolTextRules').innerHTML=rules.map(r=>`<option value="${esc(r.pattern)}">`).join('');
  $('textRuleList').innerHTML=textRuleList(rules);
  for(const button of $('textRuleList').querySelectorAll('[data-toggle-rule]'))button.onclick=()=>change(button,async()=>{
   const {pattern,category_id,family,port_mode,port_value,compatible_categories,active}=rules.find(r=>r.pattern===button.dataset.toggleRule);
   await api(path,{method:'POST',body:JSON.stringify({pattern,category_id,family,port_mode,port_value,compatible_categories,active:!active})});
   return `Etiqueta ${pattern} ${active?'desativada':'ativada'} neste projeto.`;
  });
 }
 // One change of the labels at a time: the search waits for it.
 async function change(button,write){
  button.disabled=$('dialogSubmit').disabled=true;
  try{const message=await write();rules=await api(path);paintLabels();toast(message);}catch(error){toast(error.message);}
  finally{button.disabled=$('dialogSubmit').disabled=false;}
 }
 function task(){
  const checking=$('symbolTextTask').value==='conferir',[hint,submit]=TASKS[$('symbolTextTask').value];
  $('symbolTextHint').textContent=hint;$('dialogSubmit').textContent=submit;
  $('symbolTextRule').hidden=$('symbolTextOcrLine').hidden=!checking;$('symbolTextLabels').open=checking;
 }
 $('textRuleSave').onclick=()=>change($('textRuleSave'),async()=>{
  const pattern=label(),category=$('symbolTextCategory').value,old=rules.find(r=>r.pattern===pattern);
  await saveLabel({compatible_categories:old?.compatible_categories?.includes(category)?old.compatible_categories:[category],
   ...(telecom?{family:$('textRuleFamily').value,port_mode:$('textRuleMode').value,port_value:Number($('textRulePorts').value)}:{})});
  return `Etiqueta ${pattern} guardada neste projeto.`;
 });
 $('symbolTextPattern').oninput=()=>{const rule=rules.find(r=>r.pattern===label());if(rule)$('symbolTextCategory').value=rule.category_id;};
 $('symbolTextTask').onchange=task;paintLabels();task();
}
function drawSymbolTextPreview(){
 const job=symbolTextJob;if(!job||state.file?.id!==job.file.id||state.page!==job.page)return;
 $('symbolTextPreview')?.remove();const ns='http://www.w3.org/2000/svg',g=document.createElementNS(ns,'g');g.id='symbolTextPreview';g.style.pointerEvents='none';
 for(const row of job.preview.labels.filter(r=>symbolCodeFilter==='all'||r.code===symbolCodeFilter)){
  const c=document.createElementNS(ns,'circle');c.setAttribute('cx',row.x*state.baseW);c.setAttribute('cy',row.y*state.baseH);c.setAttribute('r','5');c.setAttribute('fill','none');c.setAttribute('stroke',row.outcome==='matched'?'#2563eb':'#ef9d39');c.setAttribute('stroke-width','1.4');c.setAttribute('stroke-dasharray','2 1');g.append(c);
 }
 if(showUnlabeled)for(const row of job.preview.unlabeled_symbols){const rect=document.createElementNS(ns,'rect');rect.setAttribute('x',row.x*state.baseW-4);rect.setAttribute('y',row.y*state.baseH-4);rect.setAttribute('width','8');rect.setAttribute('height','8');rect.setAttribute('fill','none');rect.setAttribute('stroke','#a3a3a3');rect.setAttribute('stroke-width','1');g.append(rect);}
 $('plan').append(g);symbolTextBar.hidden=false;
 $('symbolTextLabel').textContent=`Prévia · ${job.preview.labels.filter(r=>symbolCodeFilter==='all'||r.code===symbolCodeFilter).length} de ${job.preview.labels.length} código(s) · nenhum ponto novo gravado`;
}
function showSymbolTextPreview(){
 const job=symbolTextJob;if(!job)return;
 if(state.file?.id!==job.file.id||state.page!==job.page){clearSymbolTextPreview();toast('A planta mudou. Gere uma nova prévia.');return;}
 const p=job.preview,c=p.counts,ports=p.by_code.some(r=>r.points_rj45);
 modal('Conferir símbolos + texto',`<div class="preview-counts"><b>${c.matched} com símbolo + texto</b><span>${c.text_only} somente por texto · símbolo a conferir</span><span>${c.ambiguous} associação(ões) ambígua(s) · não serão gravadas</span><span>${c.outlines_without_code} contorno(s) sem código legível · podem incluir legenda e detalhes</span></div><label>Filtrar a visualização por código<select id="symbolTextFilter"><option value="all">Todos os códigos</option>${p.by_code.map(r=>`<option value="${esc(r.code)}" ${symbolCodeFilter===r.code?'selected':''}>${esc(r.code)}</option>`).join('')}</select></label><label class="checkline"><input id="symbolTextOutlines" type="checkbox" ${showUnlabeled?'checked':''}> Mostrar contornos sem código na planta</label><p class="muted">Filtro de visualização. Guardar considera todos os códigos da prévia; contornos sem código não serão gravados.</p><div class="symbol-text-table"><table><thead><tr><th>Código</th><th class="num">Posições</th>${ports?'<th class="num">RJ45</th>':''}<th class="num">Símbolo + texto</th></tr></thead><tbody>${p.by_code.map(r=>`<tr><td><b>${esc(r.code)}</b></td><td class="num">${r.positions}</td>${ports?`<td class="num">${r.points_rj45}</td>`:''}<td class="num">${r.matched}</td></tr>`).join('')}</tbody></table></div><p class="muted">Contagem de candidatos, antes de revisão. Pontos existentes são reaproveitados; descartes são preservados.</p><label class="checkline"><input id="includeTextOnly" type="checkbox" checked> Guardar também os encontrados só por texto como pendência</label>${p.warnings.map(w=>`<p>${esc(w)}</p>`).join('')}<details><summary>Inspecionar ${p.labels.length} código(s) na planta</summary><div class="symbol-text-rows">${p.labels.map((r,i)=>`<button type="button" data-inspect-code="${i}"><b>${esc(r.code)}</b><span>${r.outcome==='matched'?'Símbolo + texto':r.outcome==='ambiguous'?'Ambíguo':'Somente texto'}${r.existing_id?' · já existente':''}</span><small>Localizar</small></button>`).join('')}</div></details>`,p.labels.length?async()=>{
  const result=await api(`/files/${job.file.id}/symbol-text/apply`,{method:'POST',body:JSON.stringify({preview_token:p.preview_token,include_text_only:$('includeTextOnly').checked})});
  clearSymbolTextPreview();await loadFile();$('statusFilter').value='all';$('layerFilter').value='';$('search').value='';renderRows();renderMarkers();
  toast(`${result.found} nova(s) posição(ões) pendente(s); ${result.annotated} existente(s) complementada(s).`);
 }:null,'Guardar para conferência');
 $('symbolTextFilter').onchange=()=>{symbolCodeFilter=$('symbolTextFilter').value;drawSymbolTextPreview();document.querySelectorAll('[data-inspect-code]').forEach(b=>b.hidden=symbolCodeFilter!=='all'&&p.labels[Number(b.dataset.inspectCode)].code!==symbolCodeFilter);};
 $('symbolTextOutlines').onchange=()=>{showUnlabeled=$('symbolTextOutlines').checked;drawSymbolTextPreview();};
 document.querySelectorAll('[data-inspect-code]').forEach(b=>b.onclick=()=>{
  const row=p.labels[Number(b.dataset.inspectCode)],width=90,height=width*$('viewer').clientHeight/$('viewer').clientWidth;
  state.view={x:row.x*state.baseW-width/2,y:row.y*state.baseH-height/2,w:width,h:height};applyView();drawSymbolTextPreview();$('dialog').close();
 });
}

window.addEventListener('bauen-symbol-text-result',e=>{const {result,context}=e.detail;if(state.file?.id!==context.file||state.page!==context.page){toast('Abra a planta e a página de origem para ver esta prévia.');return;}symbolTextJob={file:state.file,page:context.page,preview:result};drawSymbolTextPreview();showSymbolTextPreview();});
window.addEventListener('bauen-page-change',()=>{if(symbolTextJob&&(state.file?.id!==symbolTextJob.file.id||state.page!==symbolTextJob.page)){symbolTextBar.hidden=true;$('symbolTextPreview')?.remove();}else drawSymbolTextPreview();});

}
