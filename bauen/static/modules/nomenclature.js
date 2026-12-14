import { $, state, esc, disciplines } from './context.js';
import {register,useActions} from './registry.js';
const {applyView,loadFile,modal,renderMarkers,renderRows,taskRequest,toast}=useActions(["applyView", "loadFile", "modal", "renderMarkers", "renderRows", "taskRequest", "toast"]);
// Labels of the project and the check of marked points against them. The window is the one of Símbolo + texto.
export function initialize(){
register({checkLabels,textOutcome,textResults,textRuleList});
const outcomeTone={matched:'success',conflict:'danger',text_only:'warning',ambiguous:'warning'};
function textRuleList(rules){
 return rules.map(r=>{
  const details=[disciplines().includes(r.family)?'':r.family,r.port_mode==='suffix'?'RJ-45 pelo sufixo':r.port_value?r.port_value+' RJ-45':'',r.active?'':'desativada'];
  return `<li><b>${esc(r.pattern)}</b> → ${[state.catalog.find(c=>c.id===r.category_id)?.name||r.category_id,...details].filter(Boolean).map(esc).join(' · ')} <button type="button" data-toggle-rule="${esc(r.pattern)}">${r.active?'Desativar':'Ativar'}</button></li>`;
 }).join('')||'<li>Nenhuma etiqueta cadastrada.</li>';
}
function textOutcome(value){return {matched:'Símbolo + texto compatíveis',conflict:'Divergente · revisar',text_only:'Só texto · pendente',ambiguous:'Associação ambígua',existing_text:'Posição já cadastrada'}[value]||value;}
function textResults(result,opts){
 const stats=result.counts,ports=(result.labels||[]).some(item=>item.points_rj45);
 const cards=(result.labels||[]).slice(0,90).map((item,i)=>`<tr><td><button type="button" data-text-focus="${i}" title="Localizar na planta">${esc(item.code)}</button></td><td><span class="badge ${outcomeTone[item.outcome]||''}">${esc(textOutcome(item.outcome))}</span></td>${ports?`<td class="num">${item.points_rj45||'—'}</td>`:''}<td>${esc(item.origin)} ${Math.round(item.confidence)}%</td></tr>`).join('');
 const list=`<p><b>${result.total_labels} identificação(ões)</b>. Símbolo + texto: ${stats.matched}; divergências: ${stats.conflict}; somente texto: ${stats.text_only}; ambíguas: ${stats.ambiguous}; repetidas: ${stats.existing_text}.</p><p class="muted">${ports?'TM2 pode ser uma posição com dois RJ-45. ':''}Rótulos isolados nunca são confirmados automaticamente. Confira o enquadramento; por padrão, a faixa de legenda à direita e a margem inferior ficam fora da análise.</p>${result.warnings.map(w=>`<p class="muted">${esc(w)}</p>`).join('')}<div class="text-results"><table><thead><tr><th>Código</th><th>Resultado</th>${ports?'<th class="num">RJ-45</th>':''}<th>Leitura</th></tr></thead><tbody>${cards}</tbody></table></div>${result.total_labels>90?'<p>Exibidas as primeiras 90 linhas.</p>':''}${result.dry_run?'<p>A prévia não alterou o levantamento. Clique abaixo para vincular informações e criar apenas pendências novas.</p>':`<p><b>Aplicado:</b> ${result.applied.text_pending} nova(s) marcação(ões) pendente(s); ${result.applied.annotated} símbolo(s) com evidência textual; ${result.applied.conflicts_reopened} conflito(s) reaberto(s); ${result.applied.duplicate_suppressed} duplicata(s) evitada(s).</p>`}`;
 const show=()=>{
  modal('Conferência das etiquetas',list,result.dry_run?async()=>{
   const fileId=state.file.id;const applied=await taskRequest(`/files/${fileId}/validate-nomenclature`,{...opts,apply:true},'Gravando a conferência');if(state.file?.id!==fileId){toast('Conferência concluída na planta de origem.');return;}
   await loadFile();
   $('statusFilter').value='all';$('search').value='';renderRows();renderMarkers();
   setTimeout(()=>textResults(applied,opts),0);
  }:null,result.dry_run?'Vincular e criar pendências':'Concluído');
  $('dialogContent').querySelectorAll('[data-text-focus]').forEach(btn=>btn.onclick=e=>{
   e.preventDefault();const item=result.labels[Number(btn.dataset.textFocus)];
   const h=190*$('viewer').clientHeight/Math.max(1,$('viewer').clientWidth);
   state.view={x:item.x*state.baseW-95,y:item.y*state.baseH-h/2,w:190,h};applyView();$('dialog').close();
  });
 };
 show();
}
async function checkLabels(opts){
 const fileId=state.file.id,result=await taskRequest(`/files/${fileId}/validate-nomenclature`,opts,'Conferindo etiquetas');
 if(state.file?.id!==fileId){toast('Conferência concluída na planta de origem.');return;}
 setTimeout(()=>textResults(result,opts),0);
}
}
