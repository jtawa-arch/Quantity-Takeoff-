import { $, state, ns, esc, count, percent, settings } from './context.js';
import {register,useActions} from './registry.js';
const {api,awaitManualWrites,loadFile,loadPage,loadProject,modal,mode,normalize,projectOptions,renderFile,renderFiles,renderMarkers,renderRows,renderSummary,requestPlant,reviewPending,run,searchFields,setFocus,toast}=useActions(["api", "awaitManualWrites", "loadFile", "loadPage", "loadProject", "modal", "mode", "normalize", "projectOptions", "renderFile", "renderFiles", "renderMarkers", "renderRows", "renderSummary", "requestPlant", "reviewPending", "run", "searchFields", "setFocus", "toast"]);
export function initialize(){
register({backupLink,finishZoneDrawing,later,openCadReview,openDataSettings,openIASettings,openFileManager,openProjectManager,openZones,refreshActiveFile,refreshProjects,renderZones,showCadPreview,startZoneDrawing});
'use strict';
let zoneJob=null,cadReviewJob=null;
function later(fn){return setTimeout(fn,0);}

async function refreshProjects(preferred=state.project){
 state.projects=await api('/projects');
 state.project=state.projects.some(p=>p.id===preferred)?preferred:state.projects[0]?.id;
 projectOptions();
 if(state.project)await loadProject();
 else{
  state.file=null;state.files=[];state.marks=[];state.zones=[];state.selected.clear();
  localStorage.removeItem('bauen-q-project');renderFiles();renderFile();await renderSummary();
 }
}

async function refreshActiveFile(){
 const previous=state.file?.id;
 state.files=await api(`/projects/${state.project}/files`);
 state.file=state.files.find(f=>f.id===previous)||state.files[0]||null;
 if(state.file?.id!==previous)state.page=0;
 state.selected.clear();renderFiles();await loadFile();
}

// Plants and projects are managed in one window with two tabs.
function manage(plants,html){
 const tab=(id,label,on)=>`<button type="button" id="${id}" class="${on?'active':''}" aria-pressed="${on}"${id==='managePlants'&&!state.project?' disabled':''}>${label}</button>`;
 modal('Gerenciar plantas e projetos',`<div class="tabs">${tab('managePlants','Plantas',plants)}${tab('manageProjects','Projetos',!plants)}</div>${html}`);
 $(plants?'manageProjects':'managePlants').onclick=()=>run(plants?openProjectManager:openFileManager);
}
async function openProjectManager(){
 await awaitManualWrites();
 const projects=await api('/projects?include_archived=1');
 const current=projects.find(p=>p.id===state.project&&!p.archived);
 manage(false,`${current?`<div class="management-current"><b>${esc(current.name)}</b><div class="management-actions"><button type="button" id="renameProject">Renomear</button><button type="button" id="archiveProject">Arquivar</button><a class="backup-link" id="exportProject" href="/api/v1/projects/${encodeURIComponent(current.id)}/export" download title="Arquivo .qto com dados e plantas, para enviar a um colega">Exportar projeto</a></div></div>`:'<p>Nenhum projeto ativo selecionado.</p>'}<details class="data-import"><summary>Importar projeto (.qto)</summary><p>Abra o arquivo .qto que um colega exportou. Os dados e as plantas são conferidos antes de entrar.</p><label>Caminho do arquivo<input id="qtoSource" placeholder="Cole o caminho do arquivo .qto"></label><button type="button" id="previewProjectImport">Conferir projeto</button></details><h3>Arquivados</h3><p class="muted">O arquivamento preserva plantas, marcações e histórico. Restaure para voltar a editar.</p><div class="management-list">${projects.filter(p=>p.archived).map(p=>`<div class="management-item"><span>${esc(p.name)}</span><button type="button" data-restore-project="${esc(p.id)}">Restaurar</button></div>`).join('')||'<p class="muted">Nenhum projeto arquivado.</p>'}</div>`);
 if(current){
  $('renameProject').onclick=()=>modal('Renomear projeto',`<label>Nome<input id="managedName" required maxlength="200" value="${esc(current.name)}"></label>`,async()=>{
   await api(`/projects/${current.id}`,{method:'PATCH',body:JSON.stringify({version:current.version,name:$('managedName').value})});
   await refreshProjects(current.id);toast('Nome do projeto atualizado.');
  });
  $('archiveProject').onclick=()=>modal('Arquivar projeto',`<p>Arquivar <b>${esc(current.name)}</b>?</p><p>Ele sairá da lista de trabalho e ficará protegido contra alterações. Você pode restaurá-lo aqui.</p>`,async()=>{
   await api(`/projects/${current.id}`,{method:'PATCH',body:JSON.stringify({version:current.version,archived:true,confirm_name:current.name})});
   await refreshProjects();toast('Projeto arquivado. Plantas e histórico preservados.');
  },'Arquivar projeto');
 }
 $('previewProjectImport').onclick=()=>run(()=>previewProjectImport($('qtoSource').value.trim().replace(/^"|"$/g,'')),'Conferindo o projeto .qto…');
 document.querySelectorAll('[data-restore-project]').forEach(button=>button.onclick=()=>run(async()=>{
  const project=projects.find(p=>p.id===button.dataset.restoreProject);
  await api(`/projects/${project.id}`,{method:'PATCH',body:JSON.stringify({version:project.version,archived:false})});
  await refreshProjects(project.id);await openProjectManager();toast('Projeto restaurado.');
 },'Restaurando projeto…'));
}

// Projeto vindo de um colega: mostra o que vem e, se ele já existe aqui, pergunta o que fazer.
async function previewProjectImport(source){
 const preview=await api('/projects/import-preview',{method:'POST',body:JSON.stringify({source})});
 const when=preview.criado_em?new Date(preview.criado_em).toLocaleString('pt-BR'):'';
 const choice=preview.existe?`<fieldset class="qto-mode"><legend>Este projeto já existe neste computador${preview.nome_local?` como <b>${esc(preview.nome_local)}</b>`:''}.</legend><label class="check"><input type="radio" name="qtoMode" value="copia" checked> Criar uma cópia, sem mexer no projeto atual</label><label class="check"><input type="radio" name="qtoMode" value="substituir"> Substituir o projeto atual pelo do arquivo</label><p class="muted">Ao substituir, um backup completo é criado antes.</p></fieldset>`:'';
 modal('Importar projeto',`<p><b>${esc(preview.nome)}</b></p><p>${count(preview.plantas,'planta','plantas')} · ${count(preview.marcacoes,'ocorrência','ocorrências')} (${preview.confirmadas.toLocaleString('pt-BR')} confirmadas) · ${count(preview.levantamentos,'levantamento automático','levantamentos automáticos')}</p><p class="muted">Exportado${when?` em ${esc(when)}`:''} pela versão ${esc(preview.versao_do_app||'?')}.</p>${choice}`,async()=>{
  const modo=preview.existe?document.querySelector('input[name="qtoMode"]:checked').value:'novo';
  const result=await api('/projects/import',{method:'POST',body:JSON.stringify({source,modo,preview_token:preview.preview_token})});
  await refreshProjects(result.projeto);
  toast([modo==='substituir'?'Projeto substituído. O anterior ficou no backup.':modo==='copia'?'Cópia do projeto criada.':'Projeto importado.',...result.avisos].join(' '));
 },'Importar projeto');
}

async function openFileManager(){
 if(!state.project)return openProjectManager();
 await awaitManualWrites();
 const files=await api(`/projects/${state.project}/files?include_removed=1`);
 manage(true,`<p class="muted">Remover tira a planta e suas quantidades do levantamento. O original e as marcações ficam guardados para restauração.</p><div class="management-list">${files.map((f,i)=>`<div class="management-item"><span><b>${esc(f.name)}</b><small>${f.removed?'Removida · fora dos totais':`${f.metadata.pages.length} página(s) · ativa`}</small></span><div class="management-actions">${f.removed?`<button type="button" data-restore-file="${i}">Restaurar</button>`:`<button type="button" data-rename-file="${i}">Renomear</button><button type="button" data-remove-file="${i}">Remover</button>`}</div></div>`).join('')||'<p>Nenhuma planta importada.</p>'}</div>`);
 document.querySelectorAll('[data-rename-file]').forEach(button=>button.onclick=()=>{
  const file=files[Number(button.dataset.renameFile)];
  modal('Renomear planta',`<label>Nome<input id="managedName" required maxlength="200" value="${esc(file.name)}"></label>`,async()=>{
   await api(`/files/${file.id}`,{method:'PATCH',body:JSON.stringify({version:file.version,name:$('managedName').value})});
   await refreshActiveFile();toast('Nome da planta atualizado.');
  });
 });
 document.querySelectorAll('[data-remove-file]').forEach(button=>button.onclick=()=>{
  const file=files[Number(button.dataset.removeFile)];
  modal('Remover planta do levantamento',`<p>Remover <b>${esc(file.name)}</b>?</p><p>As quantidades desta planta sairão do resumo e das próximas exportações. Ela poderá ser restaurada com suas marcações e histórico.</p>`,async()=>{
   await api(`/files/${file.id}`,{method:'PATCH',body:JSON.stringify({version:file.version,removed:true,confirm_name:file.name})});
   await refreshActiveFile();toast('Planta removida dos totais. Dados preservados.');
  },'Remover do levantamento');
 });
 document.querySelectorAll('[data-restore-file]').forEach(button=>button.onclick=()=>run(async()=>{
  const file=files[Number(button.dataset.restoreFile)];
  await api(`/files/${file.id}`,{method:'PATCH',body:JSON.stringify({version:file.version,removed:false})});
  await refreshActiveFile();await openFileManager();toast('Planta restaurada nos totais.');
 },'Restaurando planta…'));
}

function renderZones(){
 const group=$('excludedAreas');if(!group)return;group.replaceChildren();
 if(cadReviewJob&&cadReviewJob.file.id!==state.file?.id){cadReviewJob=null;$('cadReviewBar').hidden=true;}
 const scale=$('plan').getScreenCTM()?.a||1;
 for(const zone of (state.zones||[]).filter(z=>z.page===state.page)){
  const rect=document.createElementNS(ns,'rect');
  for(const [key,value] of Object.entries({x:zone.x*state.baseW,y:zone.y*state.baseH,width:zone.width*state.baseW,height:zone.height*state.baseH}))rect.setAttribute(key,value);
  rect.setAttribute('class','exclusion-area');rect.setAttribute('vector-effect','non-scaling-stroke');
  const title=document.createElementNS(ns,'title');title.textContent='Área excluída: '+zone.name;rect.append(title);group.append(rect);
  const text=document.createElementNS(ns,'text');text.setAttribute('x',zone.x*state.baseW+5/scale);text.setAttribute('y',zone.y*state.baseH+15/scale);
  text.setAttribute('font-size',12/scale);text.setAttribute('class','exclusion-label');text.textContent=zone.name;group.append(text);
 }
}

async function openZones(){
 if(state.file?.status!=='ready'){requestPlant();return;}
 state.zones=await api(`/files/${state.file.id}/zones`);renderZones();
 const list=state.zones.filter(z=>z.page===state.page);
 modal('Áreas excluídas',`<p>Delimite legendas, carimbos e detalhes que não devem entrar no levantamento. As áreas valem para esta página nas buscas gráfica e textual, na contagem CAD e nas marcações manuais.</p><button type="button" id="addZone" class="primary">Desenhar área excluída</button><div class="management-list">${list.map((z,i)=>`<div class="management-item"><span>${esc(z.name)}</span><div class="management-actions"><button type="button" data-redraw-zone="${i}">Redesenhar</button><button type="button" data-delete-zone="${i}">Remover área</button></div></div>`).join('')||'<p class="muted">Nenhuma área excluída nesta página.</p>'}</div><p class="muted">O centro da ocorrência determina se ela está dentro da área. Antes de aplicar, você verá quantos pontos existentes sairão da contagem. Redesenhar ou remover uma área não reabre pontos excluídos automaticamente.</p>`);
 $('addZone').onclick=()=>startZoneDrawing();
 document.querySelectorAll('[data-redraw-zone]').forEach(b=>b.onclick=()=>startZoneDrawing(list[Number(b.dataset.redrawZone)]));
 document.querySelectorAll('[data-delete-zone]').forEach(b=>b.onclick=()=>{
  const zone=list[Number(b.dataset.deleteZone)],file=state.file.id;
  modal('Remover área excluída',`<p>Remover <b>${esc(zone.name)}</b>?</p><p>Novas buscas poderão usar esta região. Pontos já excluídos continuam fora dos totais até você revisá-los e reabri-los.</p>`,async()=>{
   await api(`/files/${file}/zones/${zone.id}`,{method:'DELETE',body:JSON.stringify({version:zone.version})});
   await refreshActiveFile();toast('Área removida. Exclusões anteriores preservadas.');
  },'Remover área');
 });
}

function startZoneDrawing(previous=null){
 zoneJob={file:state.file.id,page:state.page,previous};$('dialog').close();mode('zone');
 $('viewerCaption').textContent='Arraste para delimitar a área excluída. Esc cancela.';
 toast('Desenhe um retângulo sobre a legenda, carimbo ou detalhe.');
}

function finishZoneDrawing(box){
 const job=zoneJob;zoneJob=null;mode('pan');
 if(!job||job.file!==state.file?.id||job.page!==state.page){toast('A planta mudou. Desenhe a área novamente.');return;}
 const x=Math.max(0,box.x),y=Math.max(0,box.y),right=Math.min(1,box.x+box.width),bottom=Math.min(1,box.y+box.height);
 box={x,y,width:right-x,height:bottom-y};
 if(box.width<.0001||box.height<.0001){toast('Desenhe uma área dentro da página.');return;}
 modal(job.previous?'Redesenhar área excluída':'Nova área excluída',`<label>Nome<input id="zoneName" required maxlength="80" value="${esc(job.previous?.name||'Legenda / carimbo')}"></label><p>Confira na prévia o efeito sobre os pontos já existentes.</p>`,async()=>{
  const body={page:job.page,box,name:$('zoneName').value,...(job.previous?{zone_id:job.previous.id,version:job.previous.version}:{})};
  const preview=await api(`/files/${job.file}/zones/preview`,{method:'POST',body:JSON.stringify(body)});
  later(()=>modal('Conferir área excluída',`<p><b>${esc(body.name)}</b> · página ${job.page+1}</p><p><b>${preview.affected} ponto(s)</b> existente(s) serão excluídos: ${preview.confirmed} estão confirmados; ${preview.manual} são marcações manuais.</p><p>A região ficará bloqueada para novas contagens. Os registros e o histórico serão preservados.</p>`,async()=>{
   const result=await api(`/files/${job.file}/zones${job.previous?'/'+job.previous.id:''}`,{method:job.previous?'PATCH':'POST',body:JSON.stringify({...body,preview_token:preview.preview_token})});
   await refreshActiveFile();toast(`Área salva. ${result.excluded_marks} ponto(s) retirado(s) da contagem.`);
  },'Aplicar área excluída'));
 },'Ver prévia');
}

// CAD search: blocks are compared by name and attributes, never by image.
async function openCadReview(file,cat){
 const picked=state.marks.filter(m=>state.selected.has(m.id)&&m.source==='cad'),sample=picked.length===1?picked[0]:null;
 const sources=await api(`/files/${file.id}/auto-sources${sample?'?like='+encodeURIComponent(sample.id):''}`);
 if(!sources.length){toast('Não encontrei blocos CAD neste arquivo.');return;}
 const words=normalize(cat.name).split(/\s+/).filter(w=>w.length>3);
 const ticked=s=>sample?s.score>=settings().sensitivity:words.some(w=>normalize(s.name+' '+s.layer).includes(w));
 const row=(s,i)=>`<label><input type="checkbox" data-cad-source="${i}" ${ticked(s)?'checked':''}><b>${esc(s.name||'(sem nome)')}${s.name!==s.block?` <small>${esc(s.block)}</small>`:''}</b><small>Layer ${esc(s.layer||'0')} · ${count(s.candidates,'ocorrência','ocorrências')}${s.score?` · ${percent(s.score)}% de semelhança`:''}</small></label>`;
 const named=sample&&sources.find(s=>s.block===sample.block)?.name;
 modal('Buscar iguais',`<p>Equipamento: <b>${esc(cat.name)}</b>. ${sample?`Amostra: bloco <b>${esc(named||sample.block)}</b>. Os blocos iguais já vêm marcados.`:'Marque os blocos que representam este equipamento. Para ver a semelhança de cada um, selecione um bloco na planta antes de abrir esta busca.'}</p><div class="source-list">${sources.map(row).join('')}</div>${searchFields()}<p class="muted">A prévia mostra o que entra e o que fica de fora: layers ocultos, áreas excluídas e blocos já excluídos. Tudo entra como pendente.</p>`,async()=>{
  const chosen=[...document.querySelectorAll('[data-cad-source]:checked')].map(b=>sources[Number(b.dataset.cadSource)]).map(({block,layer})=>({block,layer}));
  if(!chosen.length)throw Error('Selecione pelo menos um bloco.');
  const body={category_id:cat.id,sources:chosen,sample:sample?.id??null,with_text:$('autoWithText').checked};
  const preview=await api(`/files/${file.id}/auto-count-cad/preview`,{method:'POST',body:JSON.stringify(body)});
  cadReviewJob={file,cat,body,preview,limit:percent(settings().sensitivity)};
  state.page=0;$('pageSelect').value='0';loadPage();
  $('statusFilter').value='all';$('layerFilter').value='';$('search').value='';
  state.selected=new Set(preview.eligible_ids);renderRows();renderMarkers();
  $('cadReviewLabel').textContent=`Prévia CAD · ${count(preview.counts.will_update+preview.counts.will_reopen,'alteração','alterações')}`;$('cadReviewBar').hidden=false;
  later(showCadPreview);
 },'Gerar prévia');
}

function showCadPreview(){
 const job=cadReviewJob;if(!job)return;
 const c=job.preview.counts,line=(n,one,many)=>n?count(n,one,many):'';
 const inside=[line(c.already_confirmed,'já está confirmada neste equipamento','já estão confirmadas neste equipamento'),line(c.already_pending,'já está pendente, sem mudança','já estão pendentes, sem mudança'),
  line(c.reclassified,'muda de equipamento','mudam de equipamento'),line(c.will_reopen,'confirmada está oculta ou em área excluída: volta para pendente','confirmadas estão ocultas ou em área excluída: voltam para pendente')].filter(Boolean);
 const outside=[line(c.below,`abaixo da sensibilidade de ${job.limit}%`,`abaixo da sensibilidade de ${job.limit}%`),line(c.hidden,'em layer oculto','em layers ocultos'),line(c.outside_page,'fora dos limites da planta','fora dos limites da planta'),
  line(c.excluded_zones,'dentro de área excluída','dentro de áreas excluídas'),line(c.rejected,'excluída antes','excluídas antes')].filter(Boolean);
 modal('Conferir contagem CAD',`<p><b>${esc(job.cat.name)}</b> · ${esc(job.file.name)}</p>${job.preview.warning?`<p>${esc(job.preview.warning)}</p>`:''}<div class="preview-counts"><b>${c.will_update?count(c.will_update,'ocorrência entra como pendente','ocorrências entram como pendentes'):'Nenhuma ocorrência nova'}</b>${inside.map(t=>`<span>${t}</span>`).join('')}</div>${outside.length?`<h3>Fora da contagem</h3><ul>${outside.map(t=>`<li>${t}</li>`).join('')}</ul>`:''}<button type="button" id="inspectCad">Ver seleção na planta</button><p class="muted">Se marcações ou áreas mudarem antes de aplicar, será preciso gerar outra prévia.</p>`,(c.will_update||c.will_reopen)?async()=>{
  const result=await api(`/files/${job.file.id}/auto-count-cad`,{method:'POST',body:JSON.stringify({...job.body,preview_token:job.preview.preview_token})});
  cadReviewJob=null;$('cadReviewBar').hidden=true;state.selected.clear();await loadFile();reviewPending();
  toast([line(result.pending,'ocorrência entrou como pendente.','ocorrências entraram como pendentes.'),line(result.reopened,'confirmada voltou para pendente.','confirmadas voltaram para pendente.'),'Confira e confirme em Ocorrências.'].filter(Boolean).join(' '));
 }:null,c.will_update?`Adicionar ${c.will_update.toLocaleString('pt-BR')}`:'Aplicar revisão');
 $('inspectCad').onclick=()=>{$('dialog').close();setFocus(false);};
}

function backupLink(name,label='Baixar ZIP'){return `<a class="backup-link" href="/api/v1/backups/${encodeURIComponent(name)}" download>${esc(label)}</a>`;}
async function openDataSettings(){
 await awaitManualWrites();const info=await api('/data-status');
 modal('Dados e backup',`<label>Pasta de dados<input readonly value="${esc(info.path)}" aria-label="Pasta de dados"></label><p class="muted">As próximas versões usam esta mesma pasta. O backup reúne o banco e todas as plantas, incluindo projetos arquivados e plantas removidas.</p><button type="button" id="createBackup" class="primary">Criar backup ZIP</button><div id="backupOutcome" role="status"></div><p class="muted">Ao abrir, o programa também copia o banco para <code>backups\\auto</code> e guarda as 5 últimas cópias (${(info.auto_backups||[]).length} agora). Elas não incluem as plantas.</p><h3>Backups recentes</h3><div class="management-list">${info.backups.map(b=>`<div class="management-item"><span>${esc(b.name)}<small>${(b.size/1024/1024).toFixed(1)} MB</small></span>${backupLink(b.name)}</div>`).join('')||'<p class="muted">Nenhum backup criado ainda.</p>'}</div><details class="data-import"><summary>Trazer dados anteriores / restaurar backup</summary><p>Feche a versão antiga. Informe a pasta <b>data</b> completa, a pasta do aplicativo antigo que a contém ou o caminho de um ZIP de backup BAUEN.</p>${info.empty?'<label>Caminho local<input id="importSource" placeholder="Cole o caminho da pasta ou do backup"></label><button type="button" id="previewDataImport">Conferir importação</button>':'<p>A base atual já tem projetos. Para restaurar outra base, inicie o programa com <code>--data-dir</code> apontando para uma pasta nova. A restauração não mescla nem substitui levantamentos existentes.</p>'}</details>`);
 $('createBackup').onclick=()=>run(async()=>{
  await awaitManualWrites();
  const result=await api('/backups',{method:'POST',body:'{}'});
  $('backupOutcome').innerHTML=`<p>Backup criado · ${(result.size/1024/1024).toFixed(1)} MB. ${backupLink(result.name,'Baixar backup completo')}</p>`;
  toast('Backup criado com banco e plantas. Guarde uma cópia em outro local.');
 },'Criando backup completo…');
 if($('previewDataImport'))$('previewDataImport').onclick=()=>run(async()=>{
  const source=$('importSource').value.trim().replace(/^"|"$/g,'');
  const preview=await api('/data/import-preview',{method:'POST',body:JSON.stringify({source})});
  modal('Conferir importação de dados',`<p><b>${preview.projects} projeto(s)</b>, ${preview.drawings} planta(s), ${preview.marks} marcação(ões).</p><p>Origem: ${esc(preview.source)}</p><p>Os arquivos serão copiados para a pasta fixa. A origem será preservada.</p>`,async()=>{
   await api('/data/import',{method:'POST',body:JSON.stringify({source,preview_token:preview.preview_token})});
   location.reload();
  },'Importar dados');
 },'Verificando base e arquivos…');
}

// AI goes through the BAUEN server: this computer is activated once with a code from the administrator.
async function openIASettings(){
 const info=await api('/ia'),s=info.situacao,usd=v=>`US$ ${Number(v||0).toLocaleString('pt-BR',{minimumFractionDigits:2,maximumFractionDigits:2})}`;
 const use=`<h3>Uso neste mês</h3><p>Neste computador: ${count(info.uso.levantamentos,'levantamento','levantamentos')} com a IA do servidor, ${count(info.uso.chamadas,'chamada','chamadas')}.${s?` No servidor: hoje ${usd(s.gasto_dia)} de ${usd(s.limite_dia)} por computador; no mês, ${usd(s.gasto_mes_computador)} deste computador e ${usd(s.gasto_mes_total)} de ${usd(s.limite_mes_total)} no total.`:''}</p>`;
 const privacy='<p class="muted">O programa roda neste computador. Só a IA passa pelo servidor BAUEN, que recebe recortes da planta em volta de cada achado, sem o nome do projeto nem o dos arquivos. Hoje a IA é o Gemini no plano grátis, sem custo: nesse plano, o Google pode usar o conteúdo enviado para melhorar os produtos dele. Sem conexão ou sem ativação, tudo continua funcionando sem IA.</p>';
 if(info.ativado){
  const off=info.codigo==='desativado'||info.codigo==='nao_ativado';
  modal('IA e ativação',`<p>Este computador está ativado como <b>${esc(info.nome||'')}</b>.${s&&s.ia_habilitada===false?' <span class="badge warning">IA desligada pelo administrador</span>':''}</p>${info.aviso?`<p><span class="badge warning">${off?'Sem acesso à IA':'Servidor indisponível'}</span> ${esc(info.aviso)}</p>`:''}${use}${privacy}<p><button type="button" id="iaForget">Remover a ativação deste computador</button></p>`);
  $('iaForget').onclick=()=>{if(confirm('Remover a ativação deste computador? Para usar a IA de novo, será preciso um novo código do administrador.'))run(async()=>{await api('/ia/ativacao',{method:'DELETE'});toast('Ativação removida. O programa continua sem IA.');await openIASettings();},'Removendo a ativação…');};
  return;
 }
 modal('IA e ativação',`<p>Este computador ainda não está ativado para a IA. Peça um código ao administrador. O código vale uma vez; depois, o acesso fica guardado no Gerenciador de Credenciais do Windows, nunca em arquivo.</p><label>Código de ativação<input id="iaCode" required autocomplete="off" spellcheck="false" placeholder="ABCD-EFGH-JKMN" maxlength="20"></label><label>Nome deste computador<input id="iaName" required maxlength="80" value="${esc(info.nome_padrao||'')}"></label>${privacy}`,async()=>{
  await api('/ia/ativar',{method:'POST',body:JSON.stringify({codigo:$('iaCode').value,nome:$('iaName').value})});
  toast('Computador ativado. A IA do servidor já pode ser usada no Levantamento automático.');
  await openIASettings();
 },'Ativar');
}

$('iaSettingsBtn').onclick=()=>run(openIASettings,'Consultando o servidor…');
$('manageFilesBtn').onclick=()=>run(openFileManager,'Carregando plantas e projetos…');
$('zonesBtn').onclick=()=>run(openZones,'Carregando áreas excluídas…');
$('dataSettingsBtn').onclick=()=>run(openDataSettings,'Carregando dados e backups…');
$('cadReturnPreview').onclick=showCadPreview;
$('cadCancelPreview').onclick=()=>{cadReviewJob=null;$('cadReviewBar').hidden=true;state.selected.clear();renderRows();renderMarkers();};

}
