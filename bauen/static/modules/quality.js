import {$,state,esc,count,settings,equipmentOptions} from './context.js';
import {register,useActions} from './registry.js';
const {api,modal,toast,run,taskRequest,awaitManualWrites,loadFile,renderFiles,renderRows,requestPlant,saveSettings,applyView,mode}=useActions([
 'api','modal','toast','run','taskRequest','awaitManualWrites','loadFile','renderFiles','renderRows','requestPlant','saveSettings','applyView','mode'
]);
const percent=value=>value==null?'Não definido':(value*100).toFixed(1)+'%';
const stageName=value=>value==='raw'?'Antes da revisão':'Resultado revisado';
const download=(project,tail,label)=>`<a class="quality-download" href="/api/v1/projects/${encodeURIComponent(project)}/quality/${tail}" download>${label}</a>`;

export function initialize(){
 register({openQuality});
 $('qualityBtn').onclick=()=>run(openQuality,'Abrindo Precisão…');
 $('dialogContent').addEventListener('input',e=>{if(e.target.id==='autoScore')$('autoScoreValue').textContent=e.target.value+'%';});
 window.addEventListener('bauen-quality-result',e=>{
  if(state.project!==e.detail.context.project){toast('Abra o projeto de teste de origem para ver esta avaliação.');return;}
  showQualityReport(e.detail.result,state.project);
 });
 window.addEventListener('bauen-page-change',()=>$('qualityFocus')?.remove());
}

// What changes the search comes first; the measurement against a reference stays closed until it is asked for.
async function openQuality(measuring=false){
 if(!state.project){requestPlant();return;}
 await awaitManualWrites();
 const project=state.project,info=await api(`/projects/${project}/quality`);
 if(state.project!==project)return;
 const refs=info.ground_truths,runs=info.runs,sensitivity=Math.round(settings().sensitivity*100);
 modal('Precisão',`<label>Sensibilidade da busca: <output id="autoScoreValue">${sensitivity}%</output><input id="autoScore" type="range" min="65" max="99" value="${sensitivity}"></label><p class="muted">Quanto um símbolo precisa parecer com a amostra. Aumente se aparecerem símbolos parecidos; reduza se faltarem iguais. Vale para todas as buscas.</p><label>Confirmar sem revisão a partir de (% de confiança)<input id="projectThreshold" type="number" min="65" max="100" step="1" required value="${Math.round(settings().threshold*100)}"></label><p class="muted">É o limiar do Levantamento automático e de “Confirmar todos acima de”, em Ocorrências. Os dois valores ficam guardados neste projeto.</p><details id="qualityBench"${measuring?' open':''}><summary>Medir com um gabarito${runs.length?` (${count(runs.length,'avaliação','avaliações')})`:''}</summary><p>Compara a busca com <b>duas ou três plantas conferidas manualmente</b>. Guarde os gabaritos, rode a busca em um projeto separado com os mesmos PDFs e veja os acertos e os erros.</p><p class="quality-progress"><b>${count(info.registered_reference_pages,'página conferida','páginas conferidas')}</b> em gabaritos.</p><div class="quality-actions"><button id="qualityFreeze" type="button" ${info.files.length?'':'disabled'}>1 · Guardar gabarito conferido</button><button id="qualityEvaluate" type="button" ${refs.some(r=>r.compatible&&r.independent_project)?'':'disabled'}>2 · Avaliar projeto atual</button><button id="qualityImport" type="button">Importar gabarito JSON</button><input id="qualityImportFile" type="file" accept=".json,application/json" hidden></div><p class="muted">Use um projeto para referência manual e outro para o motor. Avalie os candidatos antes de corrigir ou excluir falsos positivos. Os relatórios guardam uma cópia das previsões e do gabarito.</p><h3>Gabaritos disponíveis</h3><div class="quality-list">${refs.map(r=>`<article><b>${esc(r.name)}</b><span>${esc(r.reviewer)} · ${count(r.pages,'página','páginas')} · ${r.scopes} escopo(s) · ${r.points} posição(ões)</span><small>${esc(r.project_name)} · ${r.reviewed_automatic_labels?'Inclui automáticos declarados como revisados':'Referência manual'} · ${!r.independent_project?'projeto de referência':r.compatible?'PDFs presentes neste projeto':'importe os mesmos PDFs no projeto de teste'}</small>${download(project,`ground-truth/${r.id}.json`,'Baixar gabarito')}</article>`).join('')||'<p>Nenhum gabarito foi registrado. As contagens anteriores de candidatos não são uma medição de precisão.</p>'}</div><h3>Avaliações do projeto</h3><p class="muted">Compare versões com o mesmo gabarito, tolerância, origens e etapa de revisão. As métricas cobrem somente os escopos anotados.</p><div class="quality-table"><table><thead><tr><th>Avaliação / critérios</th><th class="num">Acertos</th><th class="num">FP</th><th class="num">Omissões</th><th class="num">Precisão</th><th class="num">Recall</th><th></th></tr></thead><tbody>${runs.map((r,i)=>`<tr><td><b>${esc(r.name)}</b><small>v${esc(r.application_version)} · ${stageName(r.stage)}<br>${esc(r.ground_truth_sha256.slice(0,12))} · ${r.tolerance_pt} pt · ${esc(r.sources.join(', '))}</small></td><td class="num">${r.candidate_metrics.tp}</td><td class="num">${r.candidate_metrics.fp}</td><td class="num">${r.candidate_metrics.fn}</td><td class="num">${percent(r.candidate_metrics.precision)}</td><td class="num">${percent(r.candidate_metrics.recall)}</td><td><button type="button" data-quality-run="${i}">Detalhes</button></td></tr>`).join('')||'<tr><td colspan="7">Nenhuma avaliação salva.</td></tr>'}</tbody></table></div><p class="muted">${esc(info.note)}</p></details>`,async()=>{
  await saveSettings({sensitivity:Number($('autoScore').value)/100,threshold:Number($('projectThreshold').value)/100});
  renderRows();toast('Ajustes guardados neste projeto.');
 },'Guardar ajustes');
 $('qualityFreeze').onclick=()=>openFreeze(project,info);
 $('qualityEvaluate').onclick=()=>openEvaluate(project,info);
 $('qualityImport').onclick=()=>$('qualityImportFile').click();
 $('qualityImportFile').onchange=async e=>{
  const file=e.target.files[0];e.target.value='';if(!file)return;
  try{
   if(file.size>10*1024*1024)throw Error('Gabarito limitado a 10 MB no navegador.');
   const ground_truth=JSON.parse(await file.text());
   await api(`/projects/${project}/quality/import`,{method:'POST',body:JSON.stringify({name:file.name.replace(/\.json$/i,''),ground_truth})});
   if(state.project===project){$('dialog').close();await openQuality(true);}toast('Gabarito importado; a declaração do revisor foi preservada.');
  }catch(error){toast(error.message);}
 };
 document.querySelectorAll('[data-quality-run]').forEach(b=>b.onclick=()=>run(async()=>{
  const r=runs[Number(b.dataset.qualityRun)];
  const snapshot=await api(`/projects/${project}/quality/runs/${r.id}.json`);
  if(state.project===project)showQualityReport({...snapshot.evaluation,id:r.id},project,snapshot);
 }));
}

function openFreeze(project,info){
 const rows=[{file_id:info.files.some(f=>f.id===state.file?.id)?state.file.id:info.files[0].id,
              page:state.page,category_id:$('category').value||state.catalog[0]?.id}];
 modal('Guardar gabarito conferido',`<p>Escolha páginas e equipamentos anotados <b>por inteiro</b>. Inclua os dispositivos reais, confira omissões e retire símbolos de legenda. Uma página com zero dispositivos também precisa dessa conferência.</p><label>Nome do gabarito<input id="qualityName" maxlength="120" value="Referência conferida" required></label><label>Nome do revisor<input id="qualityReviewer" maxlength="120" required placeholder="Quem conferiu estas páginas"></label><div id="qualityScopeRows"></div><button type="button" id="qualityAddScope">Adicionar página / equipamento</button><label class="checkline"><input id="qualityComplete" type="checkbox"> Conferi cada página/equipamento por inteiro, incluindo itens que o motor não encontrou.</label><label class="checkline"><input id="qualityReviewedAuto" type="checkbox"> Incluí marcações automáticas e revisei cada uma, além de conferir todas as omissões.</label><p class="muted">Pendências impedem salvar. O sistema registra sua declaração e congela as posições; não verifica se a conferência humana ocorreu. O gabarito não será atualizado quando você editar as marcações.</p>`,async()=>{
  if(!$('qualityComplete').checked)throw Error('Confirme a conferência completa dos escopos.');
  await awaitManualWrites();
  const result=await api(`/projects/${project}/quality/ground-truth`,{method:'POST',body:JSON.stringify({name:$('qualityName').value,reviewer:$('qualityReviewer').value,complete:true,allow_reviewed_auto:$('qualityReviewedAuto').checked,scopes:rows})});
  toast('Gabarito congelado. Rode o motor em outro projeto com os mesmos PDFs para medir os erros.');
  setTimeout(()=>{if(state.project===project)openQuality(true).catch(e=>toast(e.message));},0);
 },'Guardar referência');
 function paintRows(){
  $('qualityScopeRows').innerHTML=rows.map((r,i)=>{
   const file=info.files.find(f=>f.id===r.file_id),pages=file.pages;
   if(!pages.some(p=>p.index===r.page))r.page=0;
   const counts=info.counts.find(c=>c.file_id===r.file_id&&c.page===r.page&&c.category_id===r.category_id);
   return `<div class="quality-scope"><label>Planta<select data-q-file="${i}">${info.files.map(f=>`<option value="${esc(f.id)}" ${f.id===r.file_id?'selected':''}>${esc(f.name)}</option>`).join('')}</select></label><label>Página<select data-q-page="${i}">${pages.map(p=>`<option value="${p.index}" ${p.index===r.page?'selected':''}>${esc(p.name)}</option>`).join('')}</select></label><label>Equipamento<select data-q-category="${i}">${equipmentOptions(r.category_id)}</select></label><small>${counts?.manual_confirmed||0} manuais confirmados · ${counts?.auto_confirmed||0} automáticos confirmados · ${counts?.pending||0} pendências</small><button type="button" data-q-remove="${i}" ${rows.length===1?'disabled':''}>Remover escopo</button></div>`;
  }).join('');
  for(const [selector,key,convert] of [['[data-q-file]','file_id',String],['[data-q-page]','page',Number],['[data-q-category]','category_id',String]]){
   document.querySelectorAll(selector).forEach(b=>b.onchange=()=>{const index=Number(Object.values(b.dataset)[0]);rows[index][key]=convert(b.value);paintRows();});
  }
  document.querySelectorAll('[data-q-remove]').forEach(b=>b.onclick=()=>{rows.splice(Number(b.dataset.qRemove),1);paintRows();});
 }
 $('qualityAddScope').onclick=()=>{if(rows.length>=200){toast('Limite de 200 escopos por gabarito.');return;}rows.push({...rows.at(-1)});paintRows();};paintRows();
}

function openEvaluate(project,info){
 const refs=info.ground_truths.filter(r=>r.compatible&&r.independent_project);
 if(!refs.length){toast('Use um projeto de teste separado e importe os mesmos PDFs do gabarito.');return;}
 modal('Avaliar reconhecimento',`<label>Nome desta avaliação<input id="qualityRunName" required maxlength="120" value="Teste do motor"></label><label>Gabarito<select id="qualityReference">${refs.map(r=>`<option value="${esc(r.id)}">${esc(r.name)} · ${count(r.pages,'página','páginas')} · ${esc(r.sha256.slice(0,12))}</option>`).join('')}</select></label><label>Resultado a avaliar<select id="qualityStage"><option value="raw">Candidatos antes da revisão</option><option value="reviewed">Levantamento já revisado</option></select></label><label>Origem dos candidatos<select id="qualitySources"><option value="both">Símbolos por amostra + símbolo/texto</option><option value="pdf-auto">Somente símbolos por amostra</option><option value="pdf-text">Somente símbolo + texto / nomenclatura</option></select></label><label>Tolerância entre posições, em pontos PDF<input id="qualityTolerance" type="number" min="0.1" max="24" step="0.1" value="6" required></label><label class="checkline"><input id="qualityIndependent" type="checkbox"> Executei o reconhecimento de forma independente e não reutilizei as posições do gabarito como previsões.</label><p class="muted">A avaliação lê as posições atuais e salva um snapshot. Não altera equipamentos nem confirma candidatos. Corrigir ou descartar detecções antes de medir exige classificar o teste como resultado revisado.</p>`,async()=>{
  if(!$('qualityIndependent').checked)throw Error('Declare a independência das previsões.');
  const body={name:$('qualityRunName').value,ground_truth_id:$('qualityReference').value,prediction_stage:$('qualityStage').value,independent:true,tolerance_pt:Number($('qualityTolerance').value),sources:$('qualitySources').value==='both'?['pdf-auto','pdf-text']:[$('qualitySources').value]};
  const result=await taskRequest(`/projects/${project}/quality/evaluate`,body,'Medindo a precisão');
  if(state.project===project&&!$('dialog').open)setTimeout(()=>showQualityReport(result,project),0);
  else toast('Avaliação salva. Abra Precisão no projeto de teste para conferir.');
 },'Calcular e guardar');
}

async function showQualityReport(result,project,snapshot=null){
 if(state.project!==project){toast('Abra o projeto desta avaliação.');return;}
 const r=result,m=r.candidate_metrics;
 modal('Resultado da avaliação',`<h3>${esc(r.name)}</h3><p>v${esc(r.prediction_application_version)} · ${stageName(r.prediction_stage)} · ${r.tolerance_pt} pt · ${esc(r.sources.join(', '))}</p><div class="quality-metrics"><b>${m.tp}<small>Acertos</small></b><b>${m.fp}<small>Falsos positivos</small></b><b>${m.fn}<small>Omissões</small></b><b>${percent(m.precision)}<small>Precisão</small></b><b>${percent(m.recall)}<small>Recall</small></b><b>${percent(m.f1)}<small>F1</small></b></div><p>Precisão: proporção dos candidatos que estava correta. Recall: proporção dos dispositivos do gabarito que foi encontrada. Uma duplicata não cria dois acertos.</p>${r.warnings.map(w=>`<p>${esc(w)}</p>`).join('')}<p class="muted">${esc(r.scope_note)} ${r.ignored_predictions_outside_reviewed_scopes} candidato(s) fora dos escopos não foram avaliados.</p><div class="quality-table"><table><thead><tr><th>Página / equipamento</th><th class="num">Acertos</th><th class="num">FP</th><th class="num">Omissões</th></tr></thead><tbody>${r.scopes.map(s=>`<tr><td>Pág. ${s.page+1} · ${esc(state.catalog.find(c=>c.id===s.category_id)?.name||s.category_id)}<small>${esc(s.file_sha256.slice(0,12))}</small></td><td class="num">${s.tp}</td><td class="num">${s.fp}</td><td class="num">${s.fn}</td></tr>`).join('')}</tbody></table></div><div class="quality-actions">${download(project,`runs/${r.id}.xlsx`,'Baixar Excel')}${download(project,`runs/${r.id}.json`,'Baixar avaliação reproduzível (JSON)')}<button id="qualityInspectErrors" type="button">Inspecionar falsos positivos e omissões</button><button id="qualityBack" type="button">Voltar</button></div><div id="qualityErrors"></div><p class="muted">Gabarito ${esc(r.ground_truth_sha256)}. O relatório permanece como foi calculado, mesmo após novas edições.</p>`);
 $('qualityBack').onclick=()=>{ $('dialog').close();run(()=>openQuality(true)); };
 $('qualityInspectErrors').onclick=async()=>{
  try{
   if(!snapshot)snapshot=await api(`/projects/${project}/quality/runs/${r.id}.json`);
   const errors=[];
   for(const scope of r.scopes){
    const truth=snapshot.ground_truth.scopes.find(s=>s.file_sha256===scope.file_sha256&&s.page===scope.page&&s.category_id===scope.category_id);
    for(const id of scope.false_positive_ids){const point=snapshot.predictions.occurrences.find(p=>p.id===id);if(point)errors.push({...scope,point,type:'Falso positivo'});}
    for(const id of scope.missed_truth_ids){const point=truth.points.find(p=>p.id===id);if(point)errors.push({...scope,point,type:'Omissão'});}
   }
   $('qualityErrors').innerHTML=errors.slice(0,300).map((e,i)=>`<button type="button" data-quality-error="${i}" title="Localizar na planta">${e.type} · pág. ${e.page+1} · ${esc(e.category_id)}</button>`).join('')||'<p>Nenhum falso positivo ou omissão neste escopo.</p>';
   if(errors.length>300)$('qualityErrors').insertAdjacentHTML('beforeend','<p>Mostradas 300 posições. O JSON/Excel contém a lista completa.</p>');
   document.querySelectorAll('[data-quality-error]').forEach(b=>b.onclick=()=>run(async()=>{
    const entry=errors[Number(b.dataset.qualityError)],file=state.files.find(f=>f.sha256===entry.file_sha256);
    if(!file)throw Error('A planta de origem não está ativa neste projeto.');
    mode('pan');state.file=file;state.page=entry.page;renderFiles();await loadFile();
    const width=90,height=width*$('viewer').clientHeight/Math.max(1,$('viewer').clientWidth);
    state.view={x:entry.point.x*state.baseW-width/2,y:entry.point.y*state.baseH-height/2,w:width,h:height};applyView();
    $('qualityFocus')?.remove();const ns='http://www.w3.org/2000/svg',g=document.createElementNS(ns,'g');g.id='qualityFocus';g.setAttribute('pointer-events','none');
    const circle=document.createElementNS(ns,'circle');for(const [key,value] of Object.entries({cx:entry.point.x*state.baseW,cy:entry.point.y*state.baseH,r:5,fill:'none',stroke:'#ef9d39','stroke-width':1.2}))circle.setAttribute(key,value);g.append(circle);$('plan').append(g);
    $('viewerCaption').textContent=entry.type+' · guia do relatório, sem criar ou alterar marcações';$('dialog').close();
   }));
  }catch(error){toast(error.message);}
 };
}
