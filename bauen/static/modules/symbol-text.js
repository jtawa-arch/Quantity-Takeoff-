import {actions} from './registry.js';
const taskRequest=(...args)=>actions.taskRequest(...args);
import { $, state, esc, equipmentOptions, quickActions } from './context.js';
import {register,useActions} from './registry.js';
const {activeCategory,api,applyView,currentSearchRegion,later,loadFile,modal,openAutomatic,renderMarkers,renderRows,run,toast}=useActions(["activeCategory", "api", "applyView", "currentSearchRegion", "later", "loadFile", "modal", "openAutomatic", "renderMarkers", "renderRows", "run", "toast"]);
export function initialize(){
register({clearSymbolTextPreview,drawSymbolTextPreview,openSymbolText,showSymbolTextPreview});
'use strict';
let symbolTextJob=null,symbolCodeFilter='all',showUnlabeled=false;
const symbolTextButton=document.createElement('button');
symbolTextButton.type='button';symbolTextButton.id='symbolTextBtn';symbolTextButton.textContent='Símbolo + texto · TM1/TM2';
$('textBtn').before(symbolTextButton);symbolTextButton.onclick=()=>run(openSymbolText,'Preparando leitura de símbolos e códigos…');
quickActions.push(['Símbolo + texto TM1 TM2','Etiqueta nomenclatura OCR família','symbolTextBtn','']);
const symbolTextBar=document.createElement('div');symbolTextBar.id='symbolTextBar';symbolTextBar.className='symbol-text-bar';symbolTextBar.hidden=true;
symbolTextBar.innerHTML='<span id="symbolTextLabel"></span><button type="button" id="returnSymbolText">Voltar à prévia</button><button type="button" id="discardSymbolText">Descartar prévia</button>';
$('viewer').append(symbolTextBar);
$('returnSymbolText').onclick=showSymbolTextPreview;
$('discardSymbolText').onclick=clearSymbolTextPreview;
function clearSymbolTextPreview(){symbolTextJob=null;symbolCodeFilter='all';showUnlabeled=false;symbolTextBar.hidden=true;$('symbolTextPreview')?.remove();}
async function openSymbolText(){
 if(state.file?.kind!=='pdf'||state.file.status!=='ready'){toast('Abra uma planta PDF para cruzar símbolos e códigos.');return;}
 const file=state.file,page=state.page,project=state.project;
 const rules=await api(`/projects/${project}/nomenclature-rules`);
 const known=rules.find(r=>r.category_id===activeCategory()?.id)||rules[0];
 modal('Buscar símbolo + texto',`<p>Lê a etiqueta escrita junto de cada símbolo e cruza com o contorno mais próximo. Você confere uma prévia antes de gravar, e tudo entra como pendente.</p><label>Etiqueta<input id="symbolTextPattern" required maxlength="11" value="${esc(known?.pattern||'TM#')}" list="symbolTextRules"></label><datalist id="symbolTextRules">${rules.map(r=>`<option value="${esc(r.pattern)}">`).join('')}</datalist><p class="muted"># representa o número: TM# lê TM1, TM2, TM3…</p><label>Equipamento<select id="symbolTextCategory">${equipmentOptions(known?.category_id||activeCategory()?.id)}</select></label><label>Cor das etiquetas<select id="symbolTextColor"><option value="magenta">Magenta / rosa</option><option value="gray">Preto / cinza</option></select></label><label class="checkline"><input id="symbolTextVisible" type="checkbox"> Analisar apenas a área visível</label><p class="muted">A etiqueta fica associada ao equipamento neste projeto. Áreas excluídas são ignoradas. Plantas grandes podem levar alguns minutos.</p><button type="button" id="symbolTextSampleOnly">Buscar por amostra do símbolo</button>`,async()=>{
  const pattern=$('symbolTextPattern').value.trim().toUpperCase(),category=state.catalog.find(c=>c.id===$('symbolTextCategory').value);
  const body={page,pattern,color:$('symbolTextColor').value,region:$('symbolTextVisible').checked?currentSearchRegion():null};
  const rule=rules.find(r=>r.pattern===pattern);
  if(!rule?.active||rule.category_id!==category.id)await api(`/projects/${project}/nomenclature-rules`,{method:'POST',body:JSON.stringify({pattern,category_id:category.id,family:category.discipline})});
  const preview=await taskRequest(`/files/${file.id}/symbol-text/preview`,body,'Lendo símbolos e etiquetas');
  clearSymbolTextPreview();symbolTextJob={file,page,preview};
  drawSymbolTextPreview();if(state.file?.id===file.id&&state.page===page&&!$('dialog').open)later(showSymbolTextPreview);else toast('Leitura concluída. Use Ver resultado para conferir.');
 },'Analisar página');
 $('symbolTextPattern').oninput=()=>{const rule=rules.find(r=>r.pattern===$('symbolTextPattern').value.trim().toUpperCase());if(rule)$('symbolTextCategory').value=rule.category_id;};
 $('symbolTextSampleOnly').onclick=()=>{$('dialog').close();openAutomatic({symbolsOnly:true});};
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
