import { $, state, statusNames, esc } from './context.js';
import {register,useActions} from './registry.js';
const {api,applyView,loadPage,modal,requestPlant,run,toast}=useActions(["api", "applyView", "loadPage", "modal", "requestPlant", "run", "toast"]);
export function initialize(){
register({applyReviewWidth,exportFile,finishReviewResize,font,reflowViewer,reviewWidthBounds,setFocus,setReviewCollapsed,setSidebarCollapsed,syncSidebarToggle});
$('infoBtn').onclick=()=>{const f=state.file;if(!f){requestPlant();return;}modal('Detalhes do arquivo',`<p><b>${esc(f.name)}</b><br>${esc(f.metadata.extraction||'DWG preservado; conversão pendente.')}</p><h3>Conferência necessária</h3><ul>${f.metadata.warnings.map(w=>`<li>${esc(w)}</li>`).join('')}</ul>${f.kind==='pdf'?'<h3>Localizar texto no PDF</h3><p>Localização textual não é contagem de símbolos.</p><input id="pdfQuery" placeholder="Ex.: detector, central, portaria"><div id="pdfResults"></div>':''}${f.metadata.layers.length?`<h3>Layers (${f.metadata.layers.length})</h3><p>O filtro da tabela afeta as ocorrências; a planta preserva a visibilidade original do CAD.</p><pre>${esc(f.metadata.layers.map(l=>`${l.name} · ${l.blocks} blocos${l.off||l.frozen?' · oculto/congelado':''}`).join('\n'))}</pre>`:''}<h3>Rastreabilidade</h3><p>SHA-256 do original:</p><pre>${esc(f.sha256)}</pre>${f.metadata.conversion?`<pre>${esc(JSON.stringify(f.metadata.conversion,null,2))}</pre>`:''}`);if($('pdfQuery'))$('pdfQuery').oninput=()=>{const q=$('pdfQuery').value.toLowerCase().trim();const results=q.length>1?f.metadata.pages.flatMap(pg=>pg.texts.filter(t=>t.text.toLowerCase().includes(q)).map(t=>({...t,page:pg.index}))).slice(0,60):[];$('pdfResults').innerHTML=results.map((r,i)=>`<button type="button" data-text="${i}">${esc(r.text)} · pág. ${r.page+1}</button>`).join(' ');$('pdfResults').querySelectorAll('button').forEach(b=>b.onclick=()=>{const r=results[Number(b.dataset.text)];state.page=r.page;$('pageSelect').value=r.page;loadPage();state.view={x:r.x*state.baseW-100,y:r.y*state.baseH-70,w:200,h:140};applyView();$('dialog').close();});};};
// The export follows the floor chosen in the quantities and, below a typical floor, one of its floors.
function exportFile(format){if(!state.project){toast('Crie um projeto primeiro.');return;}const a=document.createElement('a');a.href=`/api/v1/projects/${state.project}/export.${format}`+(state.floor===null?'':'?pavimento='+encodeURIComponent(state.floor)+(state.andar===null?'':'&andar='+state.andar));a.download='';a.click();}
$('exportBtn').onclick=()=>exportFile('xlsx');$('jsonBtn').onclick=()=>exportFile('json');
// Plain names for the history. Anything new still shows up, with its code.
const historyNames={
 'project.create':'Projeto criado','project.manage':'Projeto renomeado ou arquivado','project.save':'Projeto salvo','project.finalize':'Levantamento finalizado','project.settings':'Ajustes da busca alterados','legend.decide':'Linha da legenda decidida','catalog.create':'Equipamento cadastrado','catalog.merge':'Equipamentos juntados','project.export':'Quantitativo exportado',
 'file.import':'Planta importada','reference_sheet.import':'Planta importada do acervo','file.manage':'Planta alterada','file.floor':'Pavimento da planta alterado','floor.repeat':'Pavimento tipo e repetições alterados','floor.rename':'Pavimento renomeado','file.discipline':'Disciplina da planta alterada','dwg.attach_conversion':'DXF vinculado ao DWG',
 'mark.create':'Marcação adicionada','mark.update':'Marcação atualizada',
 'auto.pdf':'Busca de símbolos iguais','auto.pdf.templates':'Busca pela biblioteca de símbolos','auto.cad':'Busca de blocos iguais','symbol_template.delete':'Amostra excluída da biblioteca','symbol_template.learn':'Desenho aprendido da marcação à mão','plant.clear':'Planta limpa',
 'symbol-text.apply':'Busca por símbolo + texto','symbol-text.create':'Marcação por símbolo + texto','symbol-text.annotate':'Etiqueta associada à marcação','nomenclature.rule':'Etiqueta cadastrada','nomenclature.validate':'Textos validados',
 'agent.validate':'Marcação encontrada pelos agentes de leitura','agent.align':'Marcação centralizada',
 'zone.create':'Área excluída criada','zone.update':'Área excluída alterada','zone.delete':'Área excluída removida',
 'pilot.label':'Exemplo do piloto salvo','pilot.export':'Base do piloto exportada','quality.reference.freeze':'Gabarito guardado','quality.reference.import':'Gabarito importado','quality.evaluate':'Precisão avaliada',
 'survey.count':'Levantamento: candidatos contados','survey.validate':'Levantamento: achados conferidos','survey.confirm':'Levantamento: resultado gravado','survey.cancel':'Levantamento cancelado','survey.fail':'Levantamento não concluído','survey.undo':'Levantamento desfeito','mark.delete':'Marcação retirada',
 'data.backup':'Backup criado','data.import':'Dados importados'
};
// The AI is free: money fields stay in the data, never on screen, so nobody thinks they are spending.
const MONEY=new Set(['custo_usd','agente_usd','custo','gasto']);
$('historyBtn').onclick=()=>run(async()=>{if(!state.project)return;const rows=await api(`/projects/${state.project}/audit`);modal('Histórico de alterações',`<p class="muted">Até 500 eventos recentes. O Excel inclui o histórico completo. “Usuário” é quem usa este computador; buscas, etapas do levantamento e agentes assinam com o próprio nome. Para desfazer um levantamento, abra o resumo dele em Levantamento automático.</p>${rows.map(r=>`<details class="audit-line"><summary>${esc(historyNames[r.action]||r.action)} <small>· ${new Date(r.created).toLocaleString('pt-BR')} · ${esc(r.author)}</small></summary>${r.reason?`<p>${esc(r.reason)}</p>`:''}${['survey.confirm','survey.undo'].includes(r.action)?`<div data-run="${esc(r.run_id)}" data-last="${r.id}"><button type="button">Ver cada ocorrência</button></div>`:''}<pre>${esc(JSON.stringify({antes:JSON.parse(r.before_json),depois:JSON.parse(r.after_json)},(key,value)=>MONEY.has(key)?undefined:value,2))}</pre></details>`).join('')||'<p>Nenhum evento.</p>'}`);
 for(const box of $('dialogContent').querySelectorAll('[data-run]'))box.querySelector('button').onclick=()=>surveyEvents(box).catch(e=>toast(e.message));
});
// One survey touches many marks. They are listed only on request, 200 at a time.
async function surveyEvents(box){
 const button=box.querySelector('button'),rows=await api(`/surveys/${box.dataset.run}/events?before=${box.dataset.last}`);
 const item=r=>{const mark=JSON.parse(r.after_json)||JSON.parse(r.before_json)||{},name=state.catalog.find(c=>c.id===mark.category_id)?.name;return `<li>${esc(historyNames[r.action]||r.action)}${name?' · '+esc(name):''}${mark.status?' · '+statusNames[mark.status]:''}<br><small>${esc(r.author)} · ${esc(r.reason||'')}</small></li>`;};
 button.insertAdjacentHTML('beforebegin',rows.length?`<ul>${rows.map(item).join('')}</ul>`:'<p>Nenhuma ocorrência mudou.</p>');
 if(rows.length<200)button.remove();else{box.dataset.last=rows.at(-1).id;button.textContent='Mostrar mais';}
}
$('railHelp').onclick=()=>modal('Como usar o BAUEN Quantitativos',`<h3>Do arquivo ao quantitativo</h3><ol><li>Crie um projeto e importe as plantas em PDF, DXF ou DWG: uma, várias de uma vez ou uma pasta inteira, também arrastando para a janela. Confirme o pavimento de cada uma, sugerido pelo nome do arquivo.</li><li>Use <b>Levantamento automático</b> para contar a planta aberta, um pavimento ou o projeto inteiro. O sistema lê a legenda, confere cada achado e confirma só o que é válido e passa do limiar. O resto fica em <b>Ocorrências</b>, no filtro <b>Pendentes</b>, com o motivo.</li><li>Para um símbolo só, escolha o equipamento e use <b>Ferramentas → Buscar iguais</b>. No PDF, desenhe um retângulo justo em volta de um símbolo. No DXF, selecione um bloco na planta ou marque os blocos na lista.</li><li>Confira os achados em <b>Ocorrências</b>. O que vem de Buscar iguais entra como <b>pendente</b> e só conta depois de confirmado. <b>Confirmar todos acima de</b> confirma de uma vez os mais seguros. Você pode reabrir qualquer decisão automática.</li><li>Complete com <b>Marcar</b>: cada clique na planta conta um equipamento.</li><li>Exporte o Excel com o total confirmado, as quantidades por pavimento, as ocorrências, as pendências e o histórico. O filtro de pavimento em <b>Quantidades</b> vale também para a exportação, na seta ao lado de <b>Finalizar</b>.</li><li>Ao terminar, use <b>Finalizar</b>, na barra da planta: a planilha e o backup <b>.bak</b> do levantamento são salvos com o mesmo nome, onde você escolher. O <b>Ctrl+S</b> também salva o .bak, e ele reabre em Gerenciar plantas e projetos → Importar projeto.</li><li>Prédio com pavimento tipo: ao importar, o título da planta e o carimbo (“Planta baixa – Tipo 1 do 7º pavimento até 10º pavimento”) são lidos e você confirma ou corrige. Sem eles, escolha o pavimento no filtro de <b>Quantidades</b> e diga, no botão <b>×1</b> ao lado, de qual a qual pavimento ele vale e quantas vezes conta, ou use <b>Ler na planta</b>. Depois disso, o filtro lista cada pavimento que o tipo atende (Pavimento 7, 8, 9 e 10), cada um com as quantidades da mesma planta; os botões 7º 8º 9º 10º acima da tabela trocam de um para outro, e a exportação segue a escolha. Em Todos os pavimentos, o tipo é uma pasta (Tipo 1) com esses pavimentos; na matriz, cada um tem a sua coluna, e na aba Por pavimento do Excel, cada um sai separado. O tipo também tem uma aba no Excel, e o total, a matriz e a exportação contam todos os pavimentos.</li></ol><h3>Onde fica cada coisa</h3><ul><li><b>Projetos e arquivos</b>, no menu da esquerda: projetos, plantas em pastas por disciplina (SDAI…) e por pavimento, e histórico. O equipamento de cada clique fica na barra de <b>Marcar</b>.</li><li><b>Ferramentas → Busca</b>: Buscar iguais, Símbolo + texto, Precisão e Áreas excluídas.</li><li><b>Ferramentas → Biblioteca</b>: Cadastrar equipamento.</li><li><b>Ferramentas → Arquivo</b>: renomear, remover, arquivar e restaurar plantas e projetos, e detalhes do arquivo.</li><li><b>BQ</b>, no cabeçalho: tamanho do texto, dados e backup, IA e ativação e, em <b>Avançado</b>, Meus símbolos (o que o sistema aprendeu; o levantamento já usa sozinho).</li><li><b>Ctrl+K</b> encontra as ferramentas pelo nome. Projetos e plantas ficam só no painel da esquerda.</li></ul><h3>Se a busca errar</h3><ul><li>Faltaram símbolos: escolha outra amostra ou reduza a sensibilidade em <b>Precisão</b>.</li><li>Apareceram símbolos parecidos: aumente a sensibilidade em <b>Precisão</b>, ou use <b>Símbolo + texto</b>, que compara também a etiqueta ao lado.</li><li>Legenda, carimbo e detalhes: retire em <b>Áreas excluídas</b>. O levantamento automático já ignora a legenda, as notas e o carimbo que reconhecer.</li><li>O levantamento automático errou: abra o resumo dele e desfaça a execução inteira. As suas marcações não mudam.</li></ul><h3>Atalhos</h3><ul><li><b>V</b> navegar · <b>C</b> marcar · <b>S</b> selecionar pontos · <b>E</b> excluir ponto · <b>Esc</b> encerrar</li><li><b>Ctrl+Z</b> e <b>Ctrl+Y</b> desfazem e refazem · <b>Ctrl+S</b> salva · <b>Ctrl+K</b> busca ações</li><li>Roda do mouse: zoom na planta. Dois cliques com o botão do meio encaixam a planta inteira na tela.</li><li>Na lista de plantas, Shift + roda troca de planta. Para mudar o pavimento ou a pasta da disciplina, arraste a planta ou use o menu ⋯ dela.</li><li>Shift + clique na planta soma pontos à seleção.</li></ul><h3>Na lista de ocorrências</h3><ul><li><b>↑</b> e <b>↓</b> percorrem a lista e mostram o ponto na planta</li><li><b>C</b> confirma · <b>Del</b> exclui da contagem · <b>Esc</b> limpa a seleção</li><li>Shift + clique seleciona um intervalo · Ctrl + clique soma ou tira um item</li></ul><h3>Como a busca funciona</h3><p>No DXF, compara nome e atributos dos blocos. No PDF desenhado, compara os traços do símbolo em qualquer rotação. Em planta escaneada, compara a imagem. A semelhança não é garantia de acerto: confira antes de confirmar.</p><h3>DWG</h3><p>Converta para DXF no ODA File Converter ou no AutoCAD e vincule o arquivo à planta.</p><h3>Limites desta versão</h3><p>Uso local, sem login nem acesso simultâneo. Conta equipamentos; não mede cabos, comprimentos ou áreas. No DXF, lê o Model Space; referências externas e blocos explodidos precisam de conferência manual. Tudo é gravado na hora, neste computador.</p>`);
// Larger text changes only the type scale; the plan keeps its own zoom.
let large=localStorage.getItem('bauen-q-font')==='large';
function font(){
  document.body.classList.toggle('large-type',large);
  $('fontBtn').setAttribute('aria-pressed',String(large));
  $('fontBtn').title=large?'Usar fonte normal':'Usar fonte maior';
}
font();
$('fontBtn').onclick=()=>{large=!large;localStorage.setItem('bauen-q-font',large?'large':'normal');font();};
// Preserve the visible center when an adjacent panel changes size.
function reflowViewer(){
  const box=$('viewer'),v=state.view;
  if(!box.clientHeight||!box.clientWidth||!v.w||!v.h)return;
  const ratio=box.clientWidth/box.clientHeight;
  const cx=v.x+v.w/2,cy=v.y+v.h/2;
  const w=v.w,h=w/ratio;
  state.view={x:cx-w/2,y:cy-h/2,w,h};applyView();
}
const sidebarCollapsed=localStorage.getItem('bauen-q-clean-projects-hidden')!=='false';
document.body.classList.toggle('sidebar-collapsed',sidebarCollapsed);
function syncSidebarToggle(){
  const shown=!document.body.classList.contains('sidebar-collapsed')&&!document.body.classList.contains('focus-mode');
  $('railProject').setAttribute('aria-expanded',String(shown));
}
syncSidebarToggle();
function setSidebarCollapsed(collapsed){
 document.body.classList.toggle('sidebar-collapsed',collapsed);
 localStorage.setItem('bauen-q-clean-projects-hidden',String(collapsed));syncSidebarToggle();
 requestAnimationFrame(reflowViewer);
}
function setReviewCollapsed(collapsed){
  $('reviewPanel').classList.toggle('collapsed',collapsed);document.body.classList.toggle('review-collapsed',collapsed);
  $('reviewToggle').setAttribute('aria-expanded',String(!collapsed));
  $('reviewToggle').setAttribute('aria-label',collapsed?'Expandir resultados':'Recolher resultados');
  $('reviewToggle').title=collapsed?'Expandir resultados':'Recolher resultados';
  localStorage.setItem('bauen-q-review-side-hidden',String(collapsed));requestAnimationFrame(reflowViewer);
}
setReviewCollapsed(localStorage.getItem('bauen-q-review-side-hidden')==='true');
$('reviewToggle').onclick=()=>setReviewCollapsed(!$('reviewPanel').classList.contains('collapsed'));
function setFocus(enabled){
  document.body.classList.toggle('focus-mode',enabled);
  $('focusBtn').setAttribute('aria-pressed',String(enabled));
  $('focusBtn').title=enabled?'Sair do modo foco':'Ampliar a planta';
  $('focusBtn').querySelector('span').textContent=enabled?'Sair do foco':'Modo foco';syncSidebarToggle();
  requestAnimationFrame(reflowViewer);
}
$('focusBtn').onclick=()=>setFocus(!document.body.classList.contains('focus-mode'));
document.addEventListener('keydown',e=>{
  if(e.key==='Escape'&&document.body.classList.contains('focus-mode')&&!$('dialog').open&&!$('commandDialog').open&&!document.querySelector('.quick-menu:popover-open'))setFocus(false);
});
const savedWidth=Number(localStorage.getItem('bauen-q-width'));if(savedWidth>=220&&savedWidth<=430)document.documentElement.style.setProperty('--side',savedWidth+'px');
let resizing=false;$('resizeHandle').onpointerdown=e=>{resizing=true;e.target.setPointerCapture(e.pointerId);};$('resizeHandle').onpointermove=e=>{if(!resizing)return;const width=Math.max(220,Math.min(430,e.clientX-64));document.documentElement.style.setProperty('--side',width+'px');localStorage.setItem('bauen-q-width',width);reflowViewer();};$('resizeHandle').onpointercancel=()=>{resizing=false;reflowViewer();};$('resizeHandle').onpointerup=()=>{resizing=false;reflowViewer();};$('resizeHandle').onkeydown=e=>{if(e.key!=='ArrowLeft'&&e.key!=='ArrowRight')return;e.preventDefault();const width=Math.max(220,Math.min(430,$('sidebar').clientWidth+(e.key==='ArrowLeft'?-20:20)));document.documentElement.style.setProperty('--side',width+'px');localStorage.setItem('bauen-q-width',width);reflowViewer();};
let resizeTimer;window.addEventListener('resize',()=>{clearTimeout(resizeTimer);resizeTimer=setTimeout(reflowViewer,150);});
// The right panel remembers the preferred width independently of viewport clamps.
const reviewResizeHandle=$('reviewResizeHandle');
let preferredReviewWidth=340,reviewResize=null,reviewReflowFrame=0;
try{const saved=Number(localStorage.getItem('bauen-q-review-width'));if(Number.isFinite(saved)&&saved>=260&&saved<=600)preferredReviewWidth=saved;}catch{}
function reviewWidthBounds(){
 const available=innerWidth<=1000?innerWidth-88:document.querySelector('.drawing-layout').clientWidth-376;
 const max=Math.max(180,Math.min(600,available));
 return {min:Math.min(260,max),max};
}
function applyReviewWidth(width,persist=false){
 const {min,max}=reviewWidthBounds(),clamped=Math.round(Math.max(min,Math.min(max,width)));
 document.documentElement.style.setProperty('--review-width',clamped+'px');
 reviewResizeHandle.setAttribute('aria-valuemin',String(min));
 reviewResizeHandle.setAttribute('aria-valuemax',String(max));
 reviewResizeHandle.setAttribute('aria-valuenow',String(clamped));
 reviewResizeHandle.setAttribute('aria-valuetext',clamped+' pixels');
 if(persist){preferredReviewWidth=Math.max(260,clamped);try{localStorage.setItem('bauen-q-review-width',String(preferredReviewWidth));}catch{}}
 if(!reviewReflowFrame)reviewReflowFrame=requestAnimationFrame(()=>{reviewReflowFrame=0;reflowViewer();});
}
reviewResizeHandle.onpointerdown=e=>{
 if(e.button!==0)return;e.preventDefault();reviewResizeHandle.focus({preventScroll:true});
 reviewResize={id:e.pointerId,x:e.clientX,width:$('reviewPanel').getBoundingClientRect().width,preferred:preferredReviewWidth};
 reviewResizeHandle.setPointerCapture(e.pointerId);document.body.classList.add('resizing-review');
};
reviewResizeHandle.onpointermove=e=>{
 if(reviewResize?.id!==e.pointerId)return;
 applyReviewWidth(reviewResize.width+reviewResize.x-e.clientX);
};
function finishReviewResize(cancel=false){
 if(!reviewResize)return;const drag=reviewResize;reviewResize=null;
 if(cancel)applyReviewWidth(drag.preferred);else applyReviewWidth($('reviewPanel').getBoundingClientRect().width,true);
 document.body.classList.remove('resizing-review');
 if(reviewResizeHandle.hasPointerCapture(drag.id))reviewResizeHandle.releasePointerCapture(drag.id);
}
reviewResizeHandle.onpointerup=()=>finishReviewResize();
reviewResizeHandle.onpointercancel=()=>finishReviewResize(true);
reviewResizeHandle.onlostpointercapture=()=>finishReviewResize();
window.addEventListener('blur',()=>finishReviewResize(true));
reviewResizeHandle.onkeydown=e=>{
 if(e.key==='Escape'&&reviewResize){e.preventDefault();finishReviewResize(true);return;}
 if(!['ArrowLeft','ArrowRight','Home','End'].includes(e.key))return;
 e.preventDefault();const {min,max}=reviewWidthBounds(),step=e.shiftKey?40:16;
 const width=$('reviewPanel').getBoundingClientRect().width;
 applyReviewWidth(e.key==='Home'?min:e.key==='End'?max:width+(e.key==='ArrowLeft'?step:-step),true);
};
window.addEventListener('resize',()=>{finishReviewResize(true);applyReviewWidth(preferredReviewWidth);});
applyReviewWidth(preferredReviewWidth);
// Manual takeoff: serial saves keep every click, even on a slow local server.

}
