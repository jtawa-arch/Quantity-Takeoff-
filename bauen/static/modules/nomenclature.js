import {actions} from './registry.js';
const taskRequest=(...args)=>actions.taskRequest(...args);
import { $, state, esc, disciplines, equipmentOptions } from './context.js';
import {register,useActions} from './registry.js';
const {api,applyView,currentSearchRegion,loadFile,modal,renderMarkers,renderRows,run,toast}=useActions(["api", "applyView", "currentSearchRegion", "loadFile", "modal", "renderMarkers", "renderRows", "run", "toast"]);
export function initialize(){
register({openNomenclatureValidation,textOutcome,textResults,textRuleList});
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
  modal('Resultado da validação por nomenclatura',list,result.dry_run?async()=>{
   const fileId=state.file.id;const applied=await taskRequest(`/files/${fileId}/validate-nomenclature`,{...opts,apply:true},'Validando nomenclaturas');if(state.file?.id!==fileId){toast('Validação concluída na planta de origem.');return;}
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
async function openNomenclatureValidation(){
 if(!state.file||state.file.kind!=='pdf'||state.file.status!=='ready'){
  toast('Abra primeiro uma planta PDF pronta.');return;
 }
 let rules=await api(`/projects/${state.project}/nomenclature-rules`);
 const bindRuleToggles=()=>{
  $('textRuleList').querySelectorAll('[data-toggle-rule]').forEach(button=>button.onclick=async()=>{
   const rule=rules.find(r=>r.pattern===button.dataset.toggleRule);button.disabled=true;$('dialogSubmit').disabled=true;
   try{
    const body=Object.fromEntries(['pattern','category_id','family','port_mode','port_value','compatible_categories'].map(k=>[k,rule[k]]));body.active=!rule.active;
    await api(`/projects/${state.project}/nomenclature-rules`,{method:'POST',body:JSON.stringify(body)});
    rules=await api(`/projects/${state.project}/nomenclature-rules`);$('textRuleList').innerHTML=textRuleList(rules);bindRuleToggles();
    toast(`Etiqueta ${rule.pattern} ${body.active?'ativada':'desativada'} neste projeto.`);
   }catch(error){toast(error.message);button.disabled=false;}
   finally{$('dialogSubmit').disabled=false;}
  });
 };
 // RJ-45 counting belongs to telecom labels; other disciplines only need label and equipment.
 const telecom=disciplines().includes('TELECOM');
 const ports=telecom?'<label>Família técnica<input id="textRuleFamily" maxlength="40" placeholder="Ex.: WIFI, RJ45"></label><label>RJ-45<select id="textRuleMode"><option value="fixed">Quantidade fixa</option><option value="suffix">Usar número final (TM#)</option></select></label><label>Quantidade fixa<input id="textRulePorts" type="number" min="0" max="96" value="0"></label>':'';
 modal('Validar textos',`<p>Cruza os símbolos já encontrados com as etiquetas escritas na planta, como TM1 e TM2, usando o texto do PDF e o OCR quando disponível.</p><details${rules.length?'':' open'}><summary>Etiquetas deste projeto</summary><ul id="textRuleList">${textRuleList(rules)}</ul><label>Etiqueta<input id="textRulePattern" maxlength="11" placeholder="AM ou TM#"></label><p class="muted"># representa o número: TM# lê TM1, TM2, TM3…</p><label>Equipamento<select id="textRuleCategory">${equipmentOptions($('category').value)}</select></label>${ports}<label class="checkline"><input id="textRuleActive" type="checkbox" checked> Etiqueta ativa</label><button type="button" id="textRuleSave">Salvar etiqueta</button></details><hr><p><b>Área analisada:</b> por segurança, o padrão considera apenas os 80% iniciais da largura e 92% da altura, evitando a legenda lateral. Se sua planta ocupa outra região, use a área visível do visualizador.</p><label class="checkline"><input type="checkbox" id="textVisibleRegion"> Usar exatamente a região visível neste momento</label><label>Cor do texto no desenho<select id="textInk"><option value="magenta">Magenta / roxo</option><option value="gray">Preto / cinza</option></select></label><label class="checkline"><input type="checkbox" id="textOcr" checked> Tentar OCR adicional (requer Tesseract instalado)</label><p class="muted">A primeira execução oferece prévia sem gravação. Depois você poderá criar ocorrências pendentes. Códigos sem símbolo associado nunca entram automaticamente no quantitativo confirmado.</p>`,async()=>{
  const opts={page:state.page,region:$('textVisibleRegion').checked?currentSearchRegion():null,color:$('textInk').value,ocr:$('textOcr').checked?'auto':'off'};
  const fileId=state.file.id;const result=await taskRequest(`/files/${fileId}/validate-nomenclature`,opts,'Lendo nomenclaturas');if(state.file?.id!==fileId){toast('Validação concluída na planta de origem.');return;}
  setTimeout(()=>textResults(result,opts),0);
 },'Analisar · prévia');
 bindRuleToggles();
 $('textRuleSave').onclick=async e=>{
  e.preventDefault();
  try{
   const pattern=$('textRulePattern').value.trim().toUpperCase();
   const old=rules.find(r=>r.pattern===pattern);
   const category=state.catalog.find(c=>c.id===$('textRuleCategory').value);
   const rule={pattern,category_id:category?.id,family:telecom?$('textRuleFamily').value:category?.discipline,
    port_mode:$('textRuleMode')?.value||'fixed',port_value:Number($('textRulePorts')?.value||0),
    compatible_categories:old?.compatible_categories?.includes($('textRuleCategory').value)?old.compatible_categories:[$('textRuleCategory').value],
    active:$('textRuleActive').checked};
   await api(`/projects/${state.project}/nomenclature-rules`,{method:'POST',body:JSON.stringify(rule)});
   rules=await api(`/projects/${state.project}/nomenclature-rules`);
   $('textRuleList').innerHTML=textRuleList(rules);bindRuleToggles();
   toast(`Etiqueta ${pattern} salva neste projeto.`);
  }catch(error){toast(error.message);}
 };
}
$('textBtn').onclick=()=>run(openNomenclatureValidation,'Carregando regras de nomenclatura…');


}
