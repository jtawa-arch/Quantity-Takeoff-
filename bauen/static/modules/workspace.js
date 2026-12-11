import { $, state, ns, statusNames, esc, quickActions } from './context.js';
import {register,useActions} from './registry.js';
const {api,applyView,fit,loadPage,modal,mode,run,setRailActive,toast,zoom}=useActions(["api", "applyView", "fit", "loadPage", "modal", "mode", "run", "setRailActive", "toast", "zoom"]);
export function initialize(){
register({applyReviewWidth,exportFile,finishReviewResize,font,reflowViewer,reviewWidthBounds,setFocus,setReviewCollapsed,setSidebarCollapsed,syncSidebarToggle,themeLabel});
$('infoBtn').onclick=()=>{const f=state.file;if(!f){toast('Importe uma planta para visualizar os detalhes.');return;}modal('Informações e critérios do arquivo',`<p><b>${esc(f.name)}</b><br>${esc(f.metadata.extraction||'DWG preservado; conversão pendente.')}</p><h3>Conferência necessária</h3><ul>${f.metadata.warnings.map(w=>`<li>${esc(w)}</li>`).join('')}</ul>${f.kind==='pdf'?'<h3>Localizar texto no PDF</h3><p>Localização textual não é contagem de símbolos.</p><input id="pdfQuery" placeholder="Ex.: detector, central, portaria"><div id="pdfResults"></div>':''}${f.metadata.layers.length?`<h3>Layers (${f.metadata.layers.length})</h3><p>O filtro da tabela afeta as ocorrências; a planta preserva a visibilidade original do CAD.</p><pre>${esc(f.metadata.layers.map(l=>`${l.name} · ${l.blocks} blocos${l.off||l.frozen?' · oculto/congelado':''}`).join('\n'))}</pre>`:''}<h3>Rastreabilidade</h3><p>SHA-256 do original:</p><pre>${esc(f.sha256)}</pre>${f.metadata.conversion?`<pre>${esc(JSON.stringify(f.metadata.conversion,null,2))}</pre>`:''}`);if($('pdfQuery'))$('pdfQuery').oninput=()=>{const q=$('pdfQuery').value.toLowerCase().trim();const results=q.length>1?f.metadata.pages.flatMap(pg=>pg.texts.filter(t=>t.text.toLowerCase().includes(q)).map(t=>({...t,page:pg.index}))).slice(0,60):[];$('pdfResults').innerHTML=results.map((r,i)=>`<button type="button" data-text="${i}">${esc(r.text)} · pág. ${r.page+1}</button>`).join(' ');$('pdfResults').querySelectorAll('button').forEach(b=>b.onclick=()=>{const r=results[Number(b.dataset.text)];state.page=r.page;$('pageSelect').value=r.page;loadPage();state.view={x:r.x*state.baseW-100,y:r.y*state.baseH-70,w:200,h:140};applyView();$('dialog').close();});};};
function exportFile(format){if(!state.project){toast('Crie um projeto primeiro.');return;}const a=document.createElement('a');a.href=`/api/v1/projects/${state.project}/export.${format}`;a.download='';a.click();}
$('exportBtn').onclick=()=>exportFile('xlsx');$('jsonBtn').onclick=()=>exportFile('json');
$('historyBtn').onclick=()=>run(async()=>{if(!state.project)return;const rows=await api(`/projects/${state.project}/audit`);const names={'project.save':'Projeto salvo','mark.create':'Marcação adicionada','mark.update':'Marcação atualizada','file.import':'Arquivo importado','project.create':'Projeto criado','project.export':'Quantitativo exportado','dwg.attach_conversion':'DXF vinculado ao DWG'};modal('Histórico de alterações',`<p class="muted">Até 500 eventos recentes. O Excel inclui o histórico completo. Uso local: os eventos não identificam usuários individuais.</p>${rows.map(r=>`<details class="audit-line"><summary>${esc(names[r.action]||r.action)} <small>· ${new Date(r.created).toLocaleString('pt-BR')}</small></summary><pre>${esc(JSON.stringify({antes:JSON.parse(r.before_json),depois:JSON.parse(r.after_json)},null,2))}</pre></details>`).join('')||'<p>Nenhum evento.</p>'}`);});
$('helpBtn').onclick=()=>modal('Como usar o BAUEN Quantitativos',`<ol><li>Crie um projeto e importe PDF, DXF ou DWG.</li><li>No PDF, aproxime somente a área da planta, escolha a disciplina e o equipamento e clique em <b>Buscar iguais</b>. Desenhe uma amostra justa sobre um símbolo real.</li><li>Comece em 86% de similaridade e deixe a pesquisa na página inteira; aumente o percentual se aparecerem itens parecidos.</li><li>No DXF, as inserções de blocos chegam como candidatos. Escolha os blocos/layers que representam o equipamento para gerar uma prévia. Confira a quantidade e as exclusões antes de confirmar.</li><li>Use <b>Marcar manualmente</b> para levantar cada equipamento com um clique, sem depender do reconhecimento. O padrão conta como confirmado; você pode escolher pendente. Ctrl+Z desfaz e Ctrl+Y refaz marcações e alterações de estado, equipamento e observação nesta sessão. Ctrl+S aguarda os pontos e confirma o salvamento do projeto. <b>Excluir ponto</b> retira uma marcação da contagem e mantém o histórico; exclua legenda, detalhes repetidos ou símbolos que não representam equipamento real.</li><li>Exporte Excel: resumo confirmado, ocorrências, pendências, excluídos, critérios e histórico.</li></ol><h3>Navegação</h3><p>Na lista Plantas, role para percorrer os arquivos e use Shift + roda para abrir a planta anterior ou seguinte. Sobre o desenho, a roda ajusta o zoom no cursor. V: navegar. C: contar. S: seleção retangular. Shift + clique/seleção: adicionar à seleção. Ctrl+K: buscar ações. Clique no nome do projeto para abrir os arquivos. Ferramentas reúne biblioteca, textos e opções avançadas.</p><h3>DWG</h3><p>Conversão para DXF pelo ODA File Converter ou AutoCAD. Você pode vincular o DXF ao DWG preservado. O administrador pode configurar BAUEN_ODA_PATH para tentar a conversão local. O DXF de saída precisa passar na leitura e auditoria.</p><h3>Biblioteca de símbolos (v0.6.1)</h3><p>Marque Guardar amostra ao quantificar. O botão Biblioteca de símbolos permite aplicar vários modelos à mesma página, inclusive os de outra planta PDF do projeto. Novas correspondências ficam pendentes. Desenhos inteiramente distintos precisam ser ensinados com um exemplo; esta versão não reconhece categorias desconhecidas por IA.</p><h3>Banco de referências</h3><p>O botão Referências (32) mostra miniaturas extraídas de legendas de projetos. Elas são apenas exemplos visuais catalogados, não equipamentos detectados nem exemplos confirmados para treinamento de IA. Os projetos 1298 usam códigos L01–L08 ainda não associados a equipamentos.</p><h3>Limites desta versão</h3><p>Piloto local, sem login ou acesso simultâneo pela rede. No PDF vetorial, a busca compara os caminhos CAD do PDF original, inclusive páginas com rotação interna. Para imagens e símbolos que não têm vetores reconhecíveis, usa a busca visual. Não é um detector universal treinado e precisa de revisão. DXF usa Model Space e blocos finais; XREFs, proxies, blocos dinâmicos e conjuntos precisam de conferência. Não mede cabos, comprimentos ou áreas. Não há integração ativa com o Orçamentos.</p><p>Se houver perda de resposta, confira as marcações antes de repetir a ação. Em Ajustes → Dados e backup você encontra a pasta fixa, cria backups e importa uma base anterior em uma instalação vazia.</p>`);
// Interface v0.7: persistent theme, text comfort, decluttered workbench.
const theme=localStorage.getItem('bauen-q-theme-v09')||'dark';
document.body.classList.toggle('dark',theme==='dark');
function themeLabel(){
  const dark=document.body.classList.contains('dark');
  $('themeBtn').title=dark?'Ativar modo claro':'Ativar modo escuro';
  $('themeBtn').setAttribute('aria-label',$('themeBtn').title);
  $('themeBtn').innerHTML=dark
   ? '<svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M4.93 4.93l1.41 1.41m11.32 11.32 1.41 1.41M2 12h2m16 0h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41"/></svg>'
   : '<svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M20 15.5A8 8 0 0 1 8.5 4a8 8 0 1 0 11.5 11.5Z"/></svg>';
}
themeLabel();
$('themeBtn').onclick=()=>{document.body.classList.toggle('dark');localStorage.setItem('bauen-q-theme-v09',document.body.classList.contains('dark')?'dark':'light');themeLabel();};
let large=localStorage.getItem('bauen-q-font')==='large';
function font(){
  document.documentElement.style.setProperty('--font',large?'16px':'15px');
  document.body.style.zoom='1'; // Don't rescale the SVG canvas along with the text.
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
  $('sidebarToggle').setAttribute('aria-expanded',String(shown));$('railProject').setAttribute('aria-expanded',String(shown));
  $('sidebarToggle').setAttribute('aria-label',shown?'Recolher menu lateral':'Expandir menu lateral');
  $('sidebarToggle').title=shown?'Recolher menu lateral':'Expandir menu lateral';
}
syncSidebarToggle();
function setSidebarCollapsed(collapsed){
 document.body.classList.toggle('sidebar-collapsed',collapsed);
 localStorage.setItem('bauen-q-clean-projects-hidden',String(collapsed));syncSidebarToggle();
 requestAnimationFrame(reflowViewer);
}
$('sidebarToggle').onclick=()=>{
 if(document.body.classList.contains('focus-mode')){setFocus(false);setSidebarCollapsed(false);}
 else setSidebarCollapsed(!document.body.classList.contains('sidebar-collapsed'));
};
function setReviewCollapsed(collapsed){
  $('reviewPanel').classList.toggle('collapsed',collapsed);document.body.classList.toggle('review-collapsed',collapsed);
  $('reviewToggle').setAttribute('aria-expanded',String(!collapsed));$('railReview').setAttribute('aria-expanded',String(!collapsed&&!document.body.classList.contains('focus-mode')));
  $('reviewToggle').setAttribute('aria-label',collapsed?'Expandir resultados':'Recolher resultados');
  $('reviewToggle').title=collapsed?'Expandir resultados':'Recolher resultados';
  localStorage.setItem('bauen-q-review-side-hidden',String(collapsed));$('reviewToggle').textContent=collapsed?'‹':'›';requestAnimationFrame(reflowViewer);
}
setReviewCollapsed(localStorage.getItem('bauen-q-review-side-hidden')==='true');
$('reviewToggle').onclick=()=>setReviewCollapsed(!$('reviewPanel').classList.contains('collapsed'));
function setFocus(enabled){
  document.body.classList.toggle('focus-mode',enabled);
  $('focusBtn').setAttribute('aria-pressed',String(enabled));
  $('focusBtn').title=enabled?'Sair do modo foco':'Ampliar a planta';
  $('focusBtn').querySelector('span').textContent=enabled?'Sair do foco':'Modo foco';syncSidebarToggle();$('railReview').setAttribute('aria-expanded',String(!enabled&&!$('reviewPanel').classList.contains('collapsed')));if(enabled)setRailActive(null);
  requestAnimationFrame(reflowViewer);
}
$('focusBtn').onclick=()=>setFocus(!document.body.classList.contains('focus-mode'));
document.addEventListener('keydown',e=>{
  if(e.key==='Escape'&&document.body.classList.contains('focus-mode')&&!$('dialog').open&&!$('commandDialog').open&&!document.querySelector('.quick-menu:popover-open'))setFocus(false);
});
const savedWidth=Number(localStorage.getItem('bauen-q-width'));if(savedWidth>=220&&savedWidth<=430)document.documentElement.style.setProperty('--side',savedWidth+'px');
let resizing=false;$('resizeHandle').onpointerdown=e=>{resizing=true;e.target.setPointerCapture(e.pointerId);};$('resizeHandle').onpointermove=e=>{if(!resizing)return;const width=Math.max(220,Math.min(430,e.clientX-48));document.documentElement.style.setProperty('--side',width+'px');localStorage.setItem('bauen-q-width',width);reflowViewer();};$('resizeHandle').onpointercancel=()=>{resizing=false;reflowViewer();};$('resizeHandle').onpointerup=()=>{resizing=false;reflowViewer();};$('resizeHandle').onkeydown=e=>{if(e.key!=='ArrowLeft'&&e.key!=='ArrowRight')return;e.preventDefault();const width=Math.max(220,Math.min(430,$('sidebar').clientWidth+(e.key==='ArrowLeft'?-20:20)));document.documentElement.style.setProperty('--side',width+'px');localStorage.setItem('bauen-q-width',width);reflowViewer();};
let resizeTimer;window.addEventListener('resize',()=>{clearTimeout(resizeTimer);resizeTimer=setTimeout(reflowViewer,150);});
// The right panel remembers the preferred width independently of viewport clamps.
const reviewResizeHandle=$('reviewResizeHandle');
let preferredReviewWidth=278,reviewResize=null,reviewReflowFrame=0;
try{const saved=Number(localStorage.getItem('bauen-q-review-width'));if(Number.isFinite(saved)&&saved>=260&&saved<=600)preferredReviewWidth=saved;}catch{}
function reviewWidthBounds(){
 const available=innerWidth<=1000?innerWidth-64:document.querySelector('.drawing-layout').clientWidth-376;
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
