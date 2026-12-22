import {$,state,esc,icon,count,percent,settings,floorName,sureness,toReview,equipmentOptions} from './context.js';
import {useActions} from './registry.js';
const {api,awaitManualWrites,enqueue,historyFor,loadPage,modal,openSheet,pickMark,renderCatalog,renderMarkers,renderRows,renderSummary,report,requestPlant,run,saveSettings,setFocus,setReviewCollapsed,showMark,showReviewTab,syncManualUI,toast}=useActions(['api','awaitManualWrites','enqueue','historyFor','loadPage','modal','openSheet','pickMark','renderCatalog','renderMarkers','renderRows','renderSummary','report','requestPlant','run','saveSettings','setFocus','setReviewCollapsed','showMark','showReviewTab','syncManualUI','toast']);
// Counter, validator and confirmer run on the server. This module starts a survey, follows it,
// shows its summary, undoes it and walks through what was left for review.
const STORED='bauen-q-survey',STAGES={contador:'Contador',validador:'Inspetor',confirmador:'Aprovador'};
const AGENT_NOTES={
 servidor:'A IA do servidor BAUEN recebe recortes da planta em volta de cada achado e, no Leitor de legenda, as linhas da legenda que as regras não reconheceram (o que ela propõe espera a sua aprovação), sem o nome do projeto nem o dos arquivos. Ela usa o Gemini, do Google, no plano gratuito: nesse plano, o Google pode usar o conteúdo enviado para melhorar os produtos dele. Se falhar ou ficar sem conexão, a etapa é feita por regras.',
 simulada:'A IA simulada serve para testar o fluxo: não usa a internet, não precisa de ativação e não gasta nada. Ela não olha o desenho: no Inspetor, repete o parecer das regras; no Leitor de legenda, sugere o equipamento pelas palavras do nome, e a sugestão espera a sua aprovação.'};
// A survey answered by the simulated AI says so wherever its result shows.
const FAKE='simulada',simulated=stages=>Object.values(stages||{}).some(s=>s?.pedida===FAKE||s?.implementacao===FAKE);
const fakeBadge='<span class="badge warning">IA simulada</span>';
const STATES={queued:'Na fila',running:'Em andamento',completed:'Concluído',cancelled:'Cancelado',failed:'Não concluído',interrupted:'Interrompido',undone:'Desfeito'};
const RULES={
 'nao-encontrado':'Estava no levantamento anterior e não foi encontrado','excluido-antes':'Ponto que você já tinha excluído',sobreposto:'Em cima de outro equipamento',repetido:'Repetido no mesmo lugar','mesmo-lugar':'Dois equipamentos para o mesmo símbolo','quase-igual':'Desenho completo, com traços a mais em volta',
 'simbolo-incompativel':'Desenho mais parecido com outro equipamento','fora-da-planta':'Fora da área da planta','sem-simbolo':'Etiqueta sem símbolo ao lado','so-referencia':'Achado só pelas Referências',
 'outro-tamanho':'Tamanho diferente do da legenda','outro-tom':'Tamanho e cor diferentes dos da legenda',etiqueta:'Etiqueta de outro equipamento',quantidade:'Quantidade fora do esperado','sem-avisador':'Acionador sem avisador por perto'
};
let shown=null,watched=null,turn=0;
const live=survey=>['queued','running'].includes(survey.estado);
const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const when=date=>new Date(date).toLocaleString('pt-BR',{dateStyle:'short',timeStyle:'short'});
const scopeName=scope=>scope.tipo==='projeto'?'Projeto inteiro':scope.tipo==='pavimento'?floorName(scope.pavimento):scope.nome+(scope.pagina?`, página ${scope.pagina+1}`:'');
const totals=t=>[count(t.confirmados,'confirmado','confirmados'),count(t.revisar,'pendente','pendentes'),count(t.rejeitados,'excluído','excluídos'),t.ja_marcados&&count(t.ja_marcados,'já marcado','já marcados')].filter(Boolean).join(' · ');
// The browser remembers the survey it follows, to show how it ended after a reload.
const remember=value=>localStorage.setItem(STORED,value);

export function initialize(){
 const panel=document.createElement('aside');panel.id='surveyPanel';panel.className='task-panel';panel.hidden=true;
 panel.setAttribute('aria-label','Levantamento automático');
 // Three columns: the line of execution, one short sentence and the buttons, always together.
 panel.innerHTML=`<b id="surveyTitle" class="sr-only"></b><ol id="surveySteps" class="steps"></ol><span id="surveyStage" role="status" aria-live="polite"></span><div class="task-actions"><button id="surveyLegend" class="primary" type="button" hidden>Aprovar legenda</button><button id="surveyResult" type="button" hidden>Ver resumo</button><button id="surveyCancel" type="button">Cancelar</button><button id="surveyAgain" type="button" hidden>Reexecutar</button><button id="surveyClose" class="icon-btn" type="button" hidden title="Fechar" aria-label="Fechar levantamento">${icon('x')}</button></div>`;
 document.querySelector('.canvas-workbench').append(panel);
 $('surveyBtn').onclick=()=>run(openSurvey,'Preparando o levantamento…');
 $('clearPlantBtn').onclick=()=>clearPlant();
 $('surveyCancel').onclick=async()=>{$('surveyCancel').disabled=true;try{await api('/surveys/'+shown.id,{method:'DELETE'});}catch(error){report(error);}};
 $('surveyAgain').onclick=()=>again(shown).catch(report);
 $('surveyResult').onclick=()=>openSurveySummary(shown.id).catch(report);
 $('surveyLegend').onclick=()=>openLegendApproval(shown).catch(report);
 $('surveyClose').onclick=()=>{remember('visto:'+shown.id);panel.hidden=true;};
 $('queueNext').onclick=()=>nextReview().catch(report);
 $('statusFilter').addEventListener('change',refreshQueue);
 window.addEventListener('bauen-page-change',refreshQueue);
 window.addEventListener('bauen-project-change',attach);
}

// ---- Progress ----

// A line of execution: one dot per stage and the line fills as it works. The numbers are in the
// summary; who did each stage (rules or AI) and its result stay in the tooltip.
function step(key,stage){
 const {estado,progresso,itens,resultados:r}=stage,done=estado==='feito',who=stage.implementacao==='regras'?'por regras':'agente de IA';
 const full=estado==='espera'?'Aguardando':!done?(key==='contador'?`${count(itens||0,'achado','achados')} até agora`:'Em andamento')
  :key==='contador'?count(itens,'candidato','candidatos'):key==='validador'?`${count(r.valido,'válido','válidos')} · ${count(r.suspeito,'suspeito','suspeitos')} · ${count(r.rejeitado,'rejeitado','rejeitados')}`:totals(r);
 return `<li data-step="${key}" data-state="${estado}" title="${esc(`${STAGES[key]} · ${who}\n${full}`)}"><i class="dot" aria-hidden="true"></i><progress max="100" value="${done?100:progresso}" aria-label="Progresso do ${STAGES[key]}"></progress><b>${STAGES[key]}</b>${stage.aviso?`<small class="warn">${esc(stage.aviso)}</small>`:''}</li>`;
}
function paint(survey){
 const running=live(survey),now=survey.andamento||{},waiting=proposals(survey);shown=survey;
 $('surveyPanel').hidden=false;
 $('surveyTitle').textContent=(running?'Levantamento automático':`Levantamento ${STATES[survey.estado].toLowerCase()}`)+' · '+scopeName(survey.escopo);
 $('surveyStage').textContent=running?now.rotulo||'Na fila…':survey.resumo?(survey.resumo.total.revisar?`${count(survey.resumo.total.revisar,'ocorrência espera','ocorrências esperam')} a sua revisão.`:'Nada ficou pendente.')+(waiting&&survey.estado!=='completed'?` A IA propôs ${count(waiting,'linha da legenda','linhas da legenda')}.`:''):survey.estado==='interrupted'?'O programa fechou antes do fim. Nada mudou no levantamento.':now.rotulo||'';
 $('surveySteps').innerHTML=now.etapas?Object.keys(STAGES).map(key=>step(key,now.etapas[key])).join(''):'';
 $('surveySteps').hidden=!now.etapas;
 // The simulated AI is for tests: its badge stays in front of the sentence while it shows.
 if(simulated({...now.etapas,...survey.resumo?.etapas}))$('surveyStage').innerHTML=`${fakeBadge} ${esc($('surveyStage').textContent)}`;
 $('surveyCancel').hidden=!running;$('surveyCancel').disabled=now.rotulo==='Cancelando…';
 $('surveyResult').hidden=!survey.resumo;$('surveyClose').hidden=running;
 $('surveyLegend').hidden=!waiting||survey.estado!=='completed';$('surveyLegend').textContent=`Aprovar legenda (${waiting})`;
 $('surveyAgain').hidden=running;$('surveyAgain').textContent=survey.resumo?'Reexecutar':'Continuar';
}
// Follows one survey until it ends. Another project or another survey takes its place.
async function watch(survey){
 if(watched===survey.id)return;
 const mine=++turn;let misses=0;
 watched=survey.id;remember(survey.id);paint(survey);
 while(live(survey)){
  await delay(650);if(mine!==turn)return;
  try{const next=await api('/surveys/'+survey.id);if(mine!==turn)return;survey=next;misses=0;paint(survey);}
  catch{if(mine!==turn)return;if(++misses>1)$('surveyStage').textContent='Sem resposta do programa. Tentando de novo…';}
 }
 watched=null;
 if(survey.estado==='completed')await reload().catch(report);
}
// New marks on the open plant, after any write still in the queue.
async function reload(){
 const file=state.file?.id;
 if(file)await enqueue(async()=>{const marks=await api(`/files/${file}/marks`);if(state.file?.id===file)state.marks=marks;});
 const kept=new Set(state.marks.map(m=>m.id));state.selected=new Set([...state.selected].filter(id=>kept.has(id)));
 renderRows();renderMarkers();refreshQueue();await renderSummary();
}
// On opening a project: the survey still running, or how the one followed here ended.
async function attach(){
 const project=state.project;watched=null;turn++;$('surveyPanel').hidden=true;
 if(!project)return;
 try{
  const {ativo,anteriores}=await api(`/projects/${project}/surveys`),last=ativo||anteriores?.[0],stored=localStorage.getItem(STORED);
  if(project!==state.project||!last)return;
  if(ativo)watch(ativo);
  else if(last.id===stored||last.estado==='interrupted'&&stored!=='visto:'+last.id){const survey=await api('/surveys/'+last.id);if(project===state.project&&!watched)paint(survey);}
 }catch{/* The button of the toolbar reports the problem. */}
}
async function again(survey){
 watch(survey.resumo?await api(`/projects/${survey.projeto}/surveys`,{method:'POST',body:JSON.stringify({escopo:survey.escopo})}):await api(`/surveys/${survey.id}/resume`,{method:'POST'}));
}

// ---- Start ----

async function openSurvey(){
 if(!state.project){requestPlant();return;}
 const project=state.project,now=settings(),[info,examples]=await Promise.all([api(`/projects/${project}/surveys`),api(`/projects/${project}/pilot`)]);
 if(info.ativo){watch(info.ativo);toast('Já há um levantamento em andamento neste projeto. Acompanhe abaixo da planta.');return;}
 if(!info.paginas){requestPlant();return;}
 const scopes=[],pages=n=>count(n,'página','páginas');
 if(state.file?.status==='ready')scopes.push([{tipo:'planta',arquivo:state.file.id,pagina:state.page},`Planta aberta: ${state.file.name}${state.file.metadata.pages.length>1?`, página ${state.page+1}`:''}`]);
 for(const floor of info.pavimentos)scopes.push([{tipo:'pavimento',pavimento:floor.pavimento},`Pavimento: ${floor.nome} (${pages(floor.paginas)})`]);
 scopes.push([{tipo:'projeto'},`Projeto inteiro (${pages(info.paginas)})`]);
 // The legend reader runs before the three stages: the rules always read, the AI only links what they could not.
 const agents=Object.entries({leitor:'Leitor de legenda',...STAGES}).map(([key,name])=>{
  const options=info.etapas[key]||[];
  return `<label>${name}<select data-stage="${key}"${options.length<2?' disabled title="Esta etapa ainda não tem agente de IA"':''}>${options.map(o=>`<option value="${esc(o.chave)}"${o.chave===now[key]?' selected':''}>${esc(o.rotulo)}</option>`).join('')}</select></label>`;
 }).join('');
 modal('Levantamento automático',`<p>O sistema lê a legenda, conta os equipamentos e confere cada achado. O que for válido e tiver confiança suficiente entra confirmado; o resto espera a sua revisão. Nada do que você marcou ou decidiu muda.</p>
  <label>Onde levantar<select id="surveyScope">${scopes.map(([,name],i)=>`<option value="${i}">${esc(name)}</option>`).join('')}</select></label>
  <p class="muted">Confirma sem revisão a partir de <b id="surveyThreshold">${percent(now.threshold)}%</b> de confiança. Para mudar, use Ferramentas → Precisão.</p>
  <details class="advanced-settings"><summary>Agentes e limites</summary>${agents}<div id="surveyAgent" hidden><label>Tempo máximo da IA (segundos)<input id="surveySeconds" type="number" min="10" max="1800" step="1" required value="${now.agente_segundos}"></label><div id="surveyAgentNote"></div></div>${examples.total?`<p class="muted">Este projeto guarda ${count(examples.total,'exemplo conferido','exemplos conferidos')} para ensinar ou medir um agente. <a href="/api/v1/projects/${project}/pilot/export.zip" download>Baixar exemplos</a></p>`:''}</details>
  ${info.anteriores.length?`<details><summary>Levantamentos anteriores (${info.anteriores.length})</summary><div class="management-list">${info.anteriores.map((s,i)=>`<div class="management-item"><div><b>${esc(scopeName(s.escopo))}</b><small>${when(s.criado)} · ${STATES[s.estado]}${s.total?' · '+totals(s.total):''}</small></div><button type="button" data-survey="${i}">${s.total?'Ver resumo':'Continuar'}</button></div>`).join('')}</div></details>`:''}`,async()=>{
  const values={};
  if(!$('surveySeconds').disabled)values.agente_segundos=Number($('surveySeconds').value);
  for(const select of $('dialogContent').querySelectorAll('[data-stage]'))values[select.dataset.stage]=select.value;
  const escopo=scopes[Number($('surveyScope').value)][0];
  await saveSettings(values);
  watch(await api(`/projects/${project}/surveys`,{method:'POST',body:JSON.stringify({escopo})}));
 },'Iniciar levantamento');
 // Limits that do not apply are disabled, so they never block the form.
 const limits=()=>{
  const chosen=[...$('dialogContent').querySelectorAll('[data-stage]')].map(s=>info.etapas[s.dataset.stage].find(o=>o.chave===s.value)).filter(o=>o?.agente);
  const agent=chosen.length>0;
  $('surveyAgent').hidden=!agent;$('surveySeconds').disabled=!agent;
  // What leaves this computer depends on who answers: say it for each chosen agent.
  $('surveyAgentNote').innerHTML=[...new Set(chosen.map(o=>o.chave))].map(key=>{const o=chosen.find(c=>c.chave===key);
   return `${AGENT_NOTES[key]?`<p class="muted">${AGENT_NOTES[key]}</p>`:''}${o.pronto?'':`<p><span class="badge warning">IA não ativada</span> ${esc(o.falta)} Até lá, a etapa é feita por regras.</p>`}`;}).join('');
 };
 for(const select of $('dialogContent').querySelectorAll('[data-stage]'))select.onchange=limits;
 limits();
 for(const button of $('dialogContent').querySelectorAll('[data-survey]'))button.onclick=()=>{
  const survey=info.anteriores[Number(button.dataset.survey)];$('dialog').close();
  (survey.total?openSurveySummary(survey.id):again(survey)).catch(report);
 };
}

// ---- Clear the plant ----
// Every point of the open page goes: the survey's and the manual ones. The drawings taught stay in
// Meus símbolos and the History keeps each point, but Ctrl+Z cannot bring them back, so it asks first.
function clearPlant(){
 const file=state.file,page=state.page;
 if(!file){toast('Abra uma planta para limpar.');return;}
 const shownMarks=state.marks.filter(m=>m.page===page&&m.status!=='rejected'),manual=shownMarks.filter(m=>m.source==='manual').length;
 if(!shownMarks.length){toast('Esta planta não tem pontos para limpar.');return;}
 const pages=(file.metadata?.pages||[]).length>1?`, página ${page+1}`:'';
 modal('Limpar levantamento da planta',`<p>Saem <b>${count(shownMarks.length,'ponto','pontos')}</b> de <b>${esc(file.name)}</b>${pages}: ${manual===shownMarks.length?(manual>1?'todos marcados à mão':'marcado à mão'):manual?`os do levantamento e ${count(manual,'marcado à mão','marcados à mão')}`:'todos do levantamento'}. A contagem da planta volta a zero.</p>
  <p class="muted">Os desenhos que você ensinou continuam em Meus símbolos, e o Histórico guarda cada ponto. Isto não volta com Ctrl+Z.</p>`,async()=>{
  await awaitManualWrites();
  const done=await api(`/files/${file.id}/clear-marks`,{method:'POST',body:JSON.stringify({page})});
  if(state.file?.id===file.id){
   state.marks=state.marks.filter(m=>m.page!==page);state.selected=new Set();
   const h=historyFor(file.id);h.undo=[];h.redo=[];
   renderRows();renderMarkers();await renderSummary();syncManualUI();
  }
  refreshQueue();
  toast(`Planta limpa: ${count(done.apagadas,'ponto saiu','pontos saíram')}.`);
 },'Limpar planta');
}

// ---- Summary and undo ----

const equipment=id=>state.catalog.find(c=>c.id===id)?.name||id;
function difference(change){
 if(!change)return 'Primeiro levantamento';
 const parts=Object.entries(change).map(([id,n])=>`${n>0?'+':'−'}${Math.abs(n)} ${equipment(id)}`);
 return parts.join(', ')||'Igual';
}
function table(rows,total){
 const numbers=r=>['confirmados','revisar','rejeitados','ja_marcados'].map(key=>`<td class="num">${r[key].toLocaleString('pt-BR')}</td>`).join('');
 return `<div class="survey-table"><table><thead><tr><th>${total?'Pavimento':'Planta'}</th><th class="num">Confirmados</th><th class="num">Pendentes</th><th class="num">Excluídos</th><th class="num">Já marcados</th><th>Desde o anterior</th></tr></thead><tbody>${rows.map(r=>`<tr><td>${esc(r.name)}</td>${numbers(r)}<td>${esc(difference(r.diferenca))}</td></tr>`).join('')}</tbody>${total&&rows.length>1?`<tfoot><tr><th>Total</th>${numbers(total)}<td></td></tr></tfoot>`:''}</table></div>`;
}
// The legend reader: what the user approved is used; what the AI proposed waits for approval.
const proposals=survey=>(survey.resumo?.etapas?.leitor?.pendentes||[]).filter(l=>l.equipamento!=='nenhum').length;
const legendReader=old=>{
 // Summaries saved before the approval had other fields: they show as nothing to approve.
 const n={...old,aprovadas:old.aprovadas||[],pendentes:old.pendentes||[]};
 const used=n.aprovadas.length?`<p>${count(n.aprovadas.length,'linha da legenda que você aprovou foi usada','linhas da legenda que você aprovou foram usadas')}:</p><ul>${n.aprovadas.map(l=>`<li>${esc(`“${l.texto}” → ${l.nome}`)}</li>`).join('')}</ul>`:'';
 const waiting=n.pendentes.filter(l=>l.equipamento!=='nenhum').length,unknown=n.pendentes.length-waiting;
 const asked=n.pedida==='regras'?'':`<p>${waiting?`A IA propôs o equipamento de ${count(waiting,'linha da legenda','linhas da legenda')} que as regras não reconheceram. Nada foi usado ainda: aprove antes, e o próximo levantamento usa o que você aprovar.`:'A IA não propôs nenhuma linha nova da legenda.'}${unknown?` Ela não reconheceu ${count(unknown,'outra linha','outras linhas')}.`:''} ${count(n.chamadas,'chamada','chamadas')}.</p>`;
 return `<h3>Leitor de legenda</h3>${asked}${used}${(n.avisos||[]).length?`<p class="muted">${esc(n.avisos.join(' '))}</p>`:''}${n.pendentes.length||n.aprovadas.length?`<p><button type="button" id="surveyLegendOpen">${waiting?'Aprovar legenda':'Ver a legenda decidida'}</button></p>`:''}`;
};
// A crop around the first symbol of a legend line, straight from the plant.
function symbolImage(line){
 const c=line.caixa,pad=Math.max(c.width,c.height)*.6,x=Math.max(0,c.x-pad),y=Math.max(0,c.y-pad);
 const params=new URLSearchParams({x,y,width:Math.min(1,c.x+c.width+pad)-x,height:Math.min(1,c.y+c.height+pad)-y,scale:4});
 return `<img class="legend-symbol" alt="Símbolo da legenda" loading="lazy" src="/api/v1/files/${encodeURIComponent(line.arquivo)}/pages/${line.pagina}/detail?${params}">`;
}
const LATER='',SKIP='nao',NEW='novo';
// The device name of a legend line, without how it is installed (same rule as names.dispositivo on the server).
const INSTALL=new Set('INSTALADO INSTALADA INSTALADOS INSTALADAS INSTALACAO FIXADO FIXADA FIXACAO EMBUTIDO EMBUTIDA SOBREPOR APARENTE MONTADO MONTADA LOCALIZADO LOCALIZADA POSICIONADO POSICIONADA PROXIMO PROXIMA JUNTO ACIMA ABAIXO ALTURA DIM EM NA NO NAS NOS COM H ATE TETO LAJE FORRO PAREDE PISO'.split(' '));
const LINKS=new Set('DE DA DO DAS DOS E PARA A TIPO'.split(' '));
const plainWord=w=>w.normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/[ºª°.]/g,' ').toUpperCase().trim().split(/\s+/).join(' ');
// Equipment names follow the catalog: first letter upper case, acronyms and codes as they are
// (Acionador de emergência PNE, Fonte auxiliar 24 VDC). Same rule as names.padrao on the server.
const ACRONYMS=new Set('PNE PCD SDAI VESDA VDC VCA VAC AC DC CDI LED IP CFTV RCE SCA BMS UPS RF GLP CO CO2 NBR ABNT PCI POE NVR DVR PTZ CA CC USB TV QDC QGBT RJ UTP HDMI IR GPS NA NF AM AV DF MM MC MR TM SPK ID'.split(' '));
const LOWER=new Set('DE DA DO DAS DOS E EM NA NO NAS NOS A O AS OS AO AOS COM SEM POR PARA OU UM UMA'.split(' '));
export function equipmentStyle(name){
 let t=String(name).split(/\s+/).join(' ').trim();
 if(t===t.toUpperCase())t=t.split(' ').map((w,n)=>{const bare=plainWord(w).replace(/[^A-Z0-9]/g,'');
  return /\d/.test(w)||(ACRONYMS.has(bare)&&!(n&&LOWER.has(bare)))||(bare.length===1&&n&&!LOWER.has(bare))?w:w.toLowerCase();}).join(' ');
 return t.charAt(0).toUpperCase()+t.slice(1);
}
export function deviceName(text){
 let t=String(text).split(/\s+/).join(' ').trim().replace(/^[-–—•·*. ]+/,'');
 for(const cut of [',',';',':','(','=',' - ',' – '])t=t.split(cut)[0];
 let words=t.split(' ').filter(Boolean);
 const stop=words.findIndex((w,n)=>{const word=plainWord(w),next=words[n+1]||'';return n>0&&(INSTALL.has(word)||(word==='A'&&(/^\d/.test(next)||plainWord(next)==='H')));});
 if(stop>0)words=words.slice(0,stop);
 while(words.length>1&&LINKS.has(plainWord(words.at(-1))))words.pop();
 return words.join(' ').slice(0,80).trim();
}
function legendRow(line,decided,index){
 const ai=line.equipamento&&line.equipamento!=='nenhum',current=decided?(decided.equipamento||SKIP):ai&&line.sugerida?line.equipamento:LATER;
 const said=line.caixa?(ai?`IA: ${line.nome} (${percent(line.confianca)}%)${line.motivo?' · '+line.motivo:''}`:'IA: não reconheceu'+(line.motivo?' · '+line.motivo:'')):'Decidida antes';
 const name=deviceName(line.texto);
 return `<div class="legend-line" data-line="${index}">${line.caixa?symbolImage(line):'<span class="legend-symbol"></span>'}<div><b>${esc(name)}</b>${name!==line.texto?`<small>${esc(line.texto)}</small>`:''}<small>${esc(said)}</small>${decided?`<small>Sua decisão: ${esc(decided.equipamento?decided.nome||decided.equipamento:'não usar')}</small>`:''}</div>
  <div class="legend-choice"><select aria-label="Equipamento de ${esc(line.texto)}"><option value="${LATER}"${current===LATER?' selected':''}>${decided?'Retirar a decisão':'Decidir depois'}</option><option value="${SKIP}"${current===SKIP?' selected':''}>Não usar esta linha</option><option value="${NEW}">+ Novo equipamento…</option>${equipmentOptions(current)}</select>
  <input class="legend-new" hidden maxlength="80" value="${esc(equipmentStyle(name))}" aria-label="Nome do equipamento novo de ${esc(line.texto)}" placeholder="Ex.: Detector multicritério"></div></div>`;
}
// The user approves, changes or refuses each proposal. Decisions stay in the project and count from the next survey on.
async function openLegendApproval(survey){
 const project=survey.projeto,n={pendentes:[],...survey.resumo.etapas.leitor},decisions=await api(`/projects/${project}/legend-links`);
 const byKey=new Map(decisions.map(d=>[d.chave,d])),seen=new Set(n.pendentes.map(l=>l.chave));
 const lines=[...n.pendentes,...decisions.filter(d=>!seen.has(d.chave)).map(d=>({chave:d.chave,texto:d.texto}))];
 const row=(l,i)=>legendRow(l,byKey.get(l.chave),i);
 const groups=[['proposed',l=>l.caixa&&l.equipamento!=='nenhum'],['unknown',l=>l.caixa&&l.equipamento==='nenhum'],['old',l=>!l.caixa]].map(([name,test])=>[name,lines.map((l,i)=>[l,i]).filter(([l])=>test(l))]);
 const [proposed,unknown,old]=groups.map(([,items])=>items.map(([l,i])=>row(l,i)).join(''));
 const counts=Object.fromEntries(groups.map(([name,items])=>[name,items.length]));
 const rerun=survey.estado==='completed';
 modal('Aprovar a legenda',`<p>As regras não reconheceram estas linhas da legenda. Escolha o equipamento de cada uma, ou “Não usar”. Só o que você aprovar entra nos levantamentos, a partir do próximo; o que ficar para depois continua esperando.</p>
  ${counts.proposed?`<div class="legend-lines">${proposed}</div>`:'<p class="muted">Nenhuma proposta nova da IA.</p>'}
  ${counts.unknown?`<details><summary>A IA não reconheceu (${counts.unknown})</summary><div class="legend-lines">${unknown}</div></details>`:''}
  ${counts.old?`<details><summary>Decididas antes (${counts.old})</summary><div class="legend-lines">${old}</div></details>`:''}
  ${rerun?'<label class="checkline"><input id="legendRerun" type="checkbox" checked> Levantar de novo agora, no mesmo escopo</label>':''}
  <p class="muted">Equipamento que não está na lista: escolha “+ Novo equipamento” e confira o nome, só o do dispositivo, sem a instalação (por exemplo, Detector multicritério). Ele entra no catálogo e o símbolo dessa linha passa a ser procurado na planta. Cada decisão fica no Histórico; os símbolos aprovados também aparecem em Meus símbolos.</p>`,async()=>{
  const itens=[];
  for(const element of $('dialogContent').querySelectorAll('[data-line]')){
   const line=lines[Number(element.dataset.line)],decided=byKey.get(line.chave),value=element.querySelector('select').value;
   const before=decided?(decided.equipamento||SKIP):LATER,suggestion=line.caixa&&line.equipamento!=='nenhum'?{sugestao:{equipamento:line.equipamento,confianca:line.confianca}}:{};
   if(value===NEW){
    const name=deviceName(element.querySelector('.legend-new').value);
    if(!name){element.querySelector('.legend-new').focus();throw Error('Escreva o nome do equipamento novo, por exemplo: Detector multicritério.');}
    itens.push({texto:line.texto,novo:name,...suggestion});continue;
   }
   if(value===before)continue;
   itens.push({texto:line.texto,equipamento:value===LATER?'esquecer':value===SKIP?null:value,...suggestion});
  }
  const rerunNow=rerun&&$('legendRerun').checked;
  if(itens.length){
   const done=await api(`/projects/${project}/legend-links`,{method:'POST',body:JSON.stringify({itens})});
   if(done.criados?.length){state.catalog=await api('/catalog');renderCatalog();}
   toast(`${count(done.mudou,'linha da legenda decidida','linhas da legenda decididas')}.${done.criados?.length?` ${count(done.criados.length,'equipamento novo no catálogo','equipamentos novos no catálogo')}: ${done.criados.map(c=>c.nome).join(', ')}.`:''}`);
  }
  if(rerunNow)watch(await api(`/projects/${project}/surveys`,{method:'POST',body:JSON.stringify({escopo:survey.escopo})}));
 },'Salvar decisões');
 // "+ Novo equipamento" opens the name box, already filled with the device name.
 for(const box of $('dialogContent').querySelectorAll('.legend-choice')){
  const select=box.querySelector('select'),input=box.querySelector('.legend-new');
  select.addEventListener('change',()=>{input.hidden=select.value!==NEW;input.required=!input.hidden;if(!input.hidden)input.select();});
 }
}
const list=(title,items)=>items.length?`<h3>${title}</h3><ul>${items.map(item=>`<li>${esc(item)}</li>`).join('')}</ul>`:'';

async function openSurveySummary(id){
 const survey=await api('/surveys/'+id),r=survey.resumo,many=r.plantas.length>1;
 const plants=r.plantas.map(p=>({...p,name:p.nome+(p.pagina?`, página ${p.pagina+1}`:'')})),from=p=>many?p.name+': ':'';
 const warnings=[...Object.values(r.etapas).map(stage=>stage.aviso).filter(Boolean),...r.avisos,...plants.flatMap(p=>(p.avisos||[]).map(text=>from(p)+text)),...(r.total.mudou?[`${count(r.total.mudou,'ponto ficou','pontos ficaram')} como você deixou, porque mudou durante o levantamento.`]:[])];
 const blocks=plants.flatMap(p=>(p.sem_equipamento||[]).map(b=>`${from(p)}${b.bloco} (${b.quantidade.toLocaleString('pt-BR')})`));
 const ignored=plants.map(p=>[p,Object.entries(p.ignorados||{})]).filter(([,list])=>list.length).map(([p,list])=>from(p)+list.map(([place,n])=>`${place}, ${n.toLocaleString('pt-BR')}`).join('; '));
 const check=r.etapas.validador,compared=check.comparacao,review=survey.estado==='completed'&&r.total.revisar>0;
 modal('Resumo do levantamento',`<p><b>${esc(scopeName(survey.escopo))}</b> · ${when(survey.criado)} · limiar de ${percent(r.limiar)}%${simulated(r.etapas)?' · '+fakeBadge:''}${survey.estado==='undone'?` · <span class="badge">Desfeito em ${when(survey.terminado)}</span>`:''}</p>
  ${table(r.pavimentos.map(p=>({...p,name:floorName(p.pavimento)})),r.total)}
  ${many?`<details><summary>Por planta (${plants.length})</summary>${table(plants)}</details>`:''}
  ${list('Avisos',warnings)}
  ${list('Na legenda, mas fora do catálogo',r.sem_catalogo)}${r.sem_catalogo.length?'<p class="muted">Cadastre o equipamento com o nome da legenda e rode de novo.</p>':''}
  ${list('Blocos sem equipamento',blocks.slice(0,40))}${blocks.length?'<p class="muted">Não deu para saber o que são. Se algum for de SDAI, classifique com Buscar iguais: o próximo levantamento usa a sua escolha.</p>':''}
  ${r.etapas.leitor?legendReader(r.etapas.leitor):''}
  ${compared?`<h3>Agente e regras</h3><p>O agente conferiu ${count(compared.analisados,'achado','achados')} e concordou com as regras em ${compared.iguais.toLocaleString('pt-BR')}. ${count(check.chamadas,'chamada','chamadas')}.${compared.modelos?.length?` Modelo: ${esc(compared.modelos.join(', '))}.`:''}${compared.revisao?` Revisão dos duvidosos: ${compared.revisao.feitos.toLocaleString('pt-BR')} de ${compared.revisao.pedidos.toLocaleString('pt-BR')}.${compared.revisao.aviso?' '+esc(compared.revisao.aviso):''}`:''}</p>${list('Avisos da IA',compared.avisos||[])}${compared.exemplos.length?`<details><summary>Onde discordaram</summary><ul>${compared.exemplos.map(e=>`<li><b>${esc(e.equipamento)}</b>: regras, ${esc(e.regras)} (${esc(e.motivo_regras)}); agente, ${esc(e.agente)} (${esc(e.motivo_agente)})</li>`).join('')}</ul></details>`:''}`:''}
  <details><summary>Como cada número foi formado</summary>${list('Motivos para revisar ou excluir',Object.entries(r.regras).map(([rule,n])=>`${RULES[rule]||rule}: ${n.toLocaleString('pt-BR')}`))}${list('Pontos ignorados',ignored)}<h3>Símbolos usados</h3><p>${count(r.biblioteca.legenda,'símbolo lido da legenda','símbolos lidos da legenda')} e ${count(r.biblioteca.amostras,'amostra sua','amostras suas')}. ${r.biblioteca.novos?`${count(r.biblioteca.novos,'símbolo novo foi','símbolos novos foram')} para Meus símbolos.`:'Nenhum símbolo novo.'}</p></details>
  ${survey.estado==='completed'?'<p><button type="button" id="surveyUndo">Desfazer este levantamento</button></p>':''}`,review?()=>{$('dialog').close();return nextReview(true);}:null,'Revisar');
 if($('surveyUndo'))$('surveyUndo').onclick=()=>undo(survey);
 if($('surveyLegendOpen'))$('surveyLegendOpen').onclick=()=>openLegendApproval(survey).catch(report);
}
function undo(survey){
 modal('Desfazer levantamento',`<p>As ocorrências que este levantamento criou saem, e as que ele mudou voltam ao que eram. Os símbolos que ele leu da legenda também saem de Meus símbolos.</p>${survey.revisadas?`<label class="checkline"><input id="surveyKeep" type="checkbox" checked> Manter ${count(survey.revisadas,'ocorrência que você já revisou','ocorrências que você já revisou')}</label>`:''}<p class="muted">Suas marcações manuais não mudam. O Histórico guarda o que foi feito e desfeito.</p>`,async()=>{
  const done=await api(`/surveys/${survey.id}/undo`,{method:'POST',body:JSON.stringify({manter_revisadas:$('surveyKeep')?.checked??true})});
  if(shown?.id===survey.id){remember('visto:'+survey.id);$('surveyPanel').hidden=true;}
  await reload();
  toast(`Levantamento desfeito: ${[count(done.apagadas,'ocorrência retirada','ocorrências retiradas'),done.restauradas&&count(done.restauradas,'devolvida ao que era','devolvidas ao que eram'),done.mantidas&&count(done.mantidas,'mantida','mantidas')].filter(Boolean).join(', ')}.`);
 },'Desfazer levantamento');
}

// ---- Review queue ----

const reviewing=()=>$('statusFilter').value==='pending';
const elsewhere=queue=>queue.filter(q=>q.arquivo!==state.file?.id||q.pagina!==state.page);
async function refreshQueue(){
 $('queueBar').hidden=!reviewing();if(!reviewing())return;
 const project=state.project,others=elsewhere(await api(`/projects/${project}/review-queue`).catch(()=>[])),left=others.reduce((sum,q)=>sum+q.quantidade,0);
 if(project!==state.project)return;
 $('queueText').textContent=left?`Menor confiança primeiro. Mais ${left.toLocaleString('pt-BR')} em ${count(others.length,'outra planta','outras plantas')}.`:'Menor confiança primeiro. Não há mais em outras plantas.';
 $('queueNext').hidden=!left;
}
// Opens the queue on the next plant or, with stay, on this one while it has something to review.
async function nextReview(stay=false){
 const queue=await api(`/projects/${state.project}/review-queue`),here=queue.find(q=>!elsewhere([q]).length);
 const at=state.files.findIndex(f=>f.id===state.file?.id),place=q=>state.files.findIndex(f=>f.id===q.arquivo);
 const after=elsewhere(queue),target=stay&&here?here:after.find(q=>place(q)>at||place(q)===at&&q.pagina>state.page)||after[0]||here;
 if(!target){toast('Nada mais pendente neste projeto.');return;}
 if(target.arquivo!==state.file?.id)await openSheet(target.arquivo);
 if(target.arquivo!==state.file?.id)return;
 if(target.pagina!==state.page){state.page=target.pagina;$('pageSelect').value=target.pagina;loadPage();}
 $('statusFilter').value='pending';$('layerFilter').value='';$('search').value='';
 setFocus(false);setReviewCollapsed(false);showReviewTab(false);refreshQueue();renderRows();renderMarkers();
 const first=state.marks.filter(m=>m.page===state.page&&toReview(m)).sort((a,b)=>sureness(a)-sureness(b))[0];
 if(first){pickMark(first.id);showMark(first);$('occurrences').focus({preventScroll:true});}
}
