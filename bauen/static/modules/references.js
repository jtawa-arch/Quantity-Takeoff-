import { $, state, ns, statusNames, esc, quickActions } from './context.js';
import {register,useActions} from './registry.js';
const {api,loadFile,modal,renderFiles,run,toast}=useActions(["api", "loadFile", "modal", "renderFiles", "run", "toast"]);
export function initialize(){
register({openReferenceSheets});
// Catalog extracted from the supplied drawings. This viewer does not certify counts.
$('referencesBtn').onclick=()=>window.open('/static/reference_library/index.html','_blank','noopener');

// Technical sheets are unlabelled references, never a source of automatic quantities.
async function openReferenceSheets(){
  if(!state.project){toast('Crie um projeto para importar uma prancha de referência.');return;}
  const sheets=await api('/reference-sheets');
  if(!sheets.length){modal('Acervo opcional de pranchas','<p>O acervo de 32 pranchas é um complemento opcional. Extraia <b>BAUEN_Acervo_32_Pranchas.zip</b> dentro da pasta deste aplicativo e reinicie.</p><p>Você pode continuar importando seus próprios projetos normalmente.</p>');return;}
  const groups=[...new Set(sheets.map(s=>s.project))];
  const sections=groups.map(group=>{
    const rows=sheets.filter(s=>s.project===group).map(s=>`<div class="sheet-reference-row">
      <img src="/api/v1/reference-sheets/${encodeURIComponent(s.id)}/preview" alt="Prévia de ${esc(s.filename)}" loading="lazy">
      <div class="sheet-reference-copy"><b>${esc(s.filename)}</b>
      <small>${esc(s.discipline)} · ${esc(s.sheet_type)} · ${esc(s.revision)} · ${s.pages} página(s)</small>
      <span>Prancha vetorial · ${Number(s.vector_paths_first_page).toLocaleString('pt-BR')} caminhos${s.text_search_limited?' · Texto pouco pesquisável':''}</span></div>
      <button type="button" data-sheetid="${esc(s.id)}" class="primary">Importar</button>
    </div>`).join('');
    return `<h3>${esc(group)} <button type="button" data-sheetgroup="${esc(group)}">Importar conjunto</button></h3>${rows}`;
  }).join('');
  modal(`Acervo técnico · ${sheets.length} pranchas`,`<p>Plantas recebidas para complementar o motor BAUEN. Escolha uma folha para adicioná-la ao projeto ativo <b>${esc(state.projects.find(p=>p.id===state.project)?.name||'')}</b> e depois ensine os símbolos que pretende contar. <b>Estas pranchas não são contagens certificadas nem exemplos rotulados de IA.</b></p><div class="sheet-reference-list">${sections}</div><p class="muted">Original, revisão e SHA-256 são preservados na importação. Uma mesma prancha não pode ser duplicada no mesmo projeto.</p>`);
  $('dialogContent').querySelectorAll('[data-sheetgroup]').forEach(button=>button.onclick=()=>run(async()=>{
    const group=sheets.filter(s=>s.project===button.dataset.sheetgroup),failures=[];
    const existing=new Set(state.files.map(f=>f.sha256));let imported=0,lastId=null;
    for(const sheet of group){
      if(existing.has(sheet.sha256))continue;
      try{const result=await api(`/projects/${state.project}/reference-sheets/${encodeURIComponent(sheet.id)}/import`,{method:'POST'});lastId=result.id;existing.add(sheet.sha256);imported++;}
      catch(error){failures.push(sheet.filename+': '+error.message);}
    }
    state.files=await api(`/projects/${state.project}/files`);
    if(lastId){state.file=state.files.find(f=>f.id===lastId);state.page=0;renderFiles();await loadFile();}
    $('dialog').close();
    if(failures.length)modal('Resultado da importação',`<p>${imported} prancha(s) importada(s).</p><pre>${esc(failures.join('\n'))}</pre>`);
    else toast(`${imported} prancha(s) importada(s). As que já estavam no projeto foram mantidas.`);
  },'Importando conjunto de pranchas…'));
  $('dialogContent').querySelectorAll('[data-sheetid]').forEach(button=>button.onclick=()=>run(async()=>{
    const id=button.dataset.sheetid;
    const imported=await api(`/projects/${state.project}/reference-sheets/${encodeURIComponent(id)}/import`,{method:'POST'});
    state.files=await api(`/projects/${state.project}/files`);
    state.file=state.files.find(f=>f.id===imported.id);
    state.page=0;
    renderFiles();
    await loadFile();
    $('dialog').close();
    toast('Prancha importada. Escolha um símbolo e confira cada candidata antes do quantitativo.');
  },'Importando prancha de referência…'));
}
$('sheetsBtn').onclick=()=>run(openReferenceSheets,'Carregando acervo técnico…');
api('/reference-sheets').then(rows=>$('sheetsBtn').querySelector('.mini-count').textContent=rows.length).catch(()=>{});

// Segunda etapa opt-in. Preserva o motor de detecção por símbolos, marcações
// confirmadas e a contabilidade; texto sozinho é sempre apenas pendência.

}
