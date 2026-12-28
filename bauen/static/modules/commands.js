import { $, state, esc } from './context.js';
import {register,useActions} from './registry.js';
const {mode,normalize,openReview,saveProject,setReviewCollapsed,setSidebarCollapsed}=useActions(["mode", "normalize", "openReview", "saveProject", "setReviewCollapsed", "setSidebarCollapsed"]);
export function initialize(){
register({closeQuickMenus,executeQuickAction,openQuickActions,paintQuickActions,positionQuickMenu});
'use strict';
// Ctrl+K: the same actions and names of the screen. Each one presses its button; the ones without a button call a function.
// Projects, new project and plant import stay only in the side panel: there they are always one click away.
const quickActions=[
 ...($('sheetsBtn')?[['Importar do acervo','Plantas técnicas de referência','sheetsBtn']]:[]),
 ['Levantamento automático','Contar sozinho legenda agentes IA revisar resumo desfazer','surveyBtn'],
 ['Limpar levantamento da planta','Zerar apagar todos pontos contagem recomeçar','clearPlantBtn'],
 ['Marcar equipamentos','Contagem manual adicionar ponto',()=>mode('count'),'C'],
 ['Buscar iguais','Símbolos blocos amostra quantificar reconhecimento','autoBtn'],
 ['Símbolo + texto','Etiqueta nomenclatura TM1 TM2 OCR validar conferir textos','symbolTextBtn'],
 ['Precisão','Sensibilidade limiar confiança motor gabarito acertos falsos positivos omissões recall avaliação','qualityBtn'],
 ['Áreas excluídas','Legenda carimbo detalhe excluir zona','zonesBtn'],
 ['Meus símbolos','Biblioteca amostras ensinadas modelos','symbolsBtn'],
 ['Cadastrar equipamento','Adicionar categoria catálogo','newCategory'],
 ['Juntar equipamentos','Repetido duplicado duplicidade mesclar unir catálogo','mergeCategory'],
 ['Gerenciar plantas e projetos','Renomear remover arquivar restaurar arquivo','manageFilesBtn'],
 ['Detalhes do arquivo','Informações critérios layers SHA localizar texto','infoBtn'],
 ['Quantidades e ocorrências','Resultados totais revisão',openReview],
 ['Pavimento tipo e repetições','Repetir multiplicar vezes andares iguais prédio intervalo do 1º ao 10º ler planta título','repeatBtn'],
 ['Exportar Excel','Baixar planilha XLSX quantitativo','exportBtn'],
 ['Exportar JSON','Baixar dados','jsonBtn'],
 ['Histórico','Auditoria alterações eventos','historyBtn'],
 ['Salvar projeto','Gravar backup .bak',saveProject,'Ctrl S'],
 ['Finalizar levantamento','Salvar planilha e backup .bak juntos entregar','finishBtn'],
 ['Desfazer alteração','Voltar','undoManual','Ctrl Z'],
 ['Refazer alteração','Repetir','redoManual','Ctrl Y'],
 ['Modo foco','Ampliar planta tela painéis','focusBtn'],
 ['Tela cheia de apresentação','Reunião projetor','presentationBtn'],
 ['Dados e backup','ZIP cópia segurança restaurar migrar pasta','dataSettingsBtn'],
 ['IA e ativação','Inteligência artificial código ativar computador uso servidor','iaSettingsBtn'],
 ['Ajuda e atalhos','Como usar instruções','railHelp']
];
const quickMenus=[...document.querySelectorAll('.quick-menu')];
function closeQuickMenus(){for(const menu of quickMenus)if(menu.matches(':popover-open'))menu.hidePopover();}
// The menu of a plant has one trigger per plant and keeps the one in use; the others have a single trigger.
const triggerOf=menu=>menu.trigger||document.querySelector(`[popovertarget="${menu.id}"]`);
function positionQuickMenu(menu){
 const trigger=triggerOf(menu);if(!trigger)return;
 const rect=trigger.getBoundingClientRect(),w=menu.offsetWidth;
 const left=Math.max(8,Math.min(innerWidth-w-8,['toolsMenu','surveyMenu'].includes(menu.id)?rect.left:rect.right-w));
 // A trigger at the bottom of the screen opens its menu upwards.
 const below=innerHeight-rect.bottom-16,above=rect.top-16,up=below<Math.min(menu.scrollHeight,160)&&above>below;
 menu.style.maxHeight=Math.max(100,up?above:below)+'px';
 menu.style.left=left+'px';menu.style.top=(up?rect.top-7-menu.offsetHeight:Math.min(rect.bottom+7,innerHeight-100))+'px';
}
document.addEventListener('keydown',e=>{
 const trigger=e.key==='ArrowDown'&&e.target.closest?.('[popovertarget]');if(!trigger)return;
 const menu=$(trigger.getAttribute('popovertarget'));e.preventDefault();if(!menu.matches(':popover-open'))trigger.click();
 positionQuickMenu(menu);menu.querySelector('button:not(:disabled),input')?.focus();
});
for(const menu of quickMenus){
 menu.addEventListener('toggle',e=>{const open=e.newState==='open';triggerOf(menu)?.setAttribute('aria-expanded',String(open));if(open)positionQuickMenu(menu);});
 menu.addEventListener('keydown',e=>{
  if(!['ArrowDown','ArrowUp','Home','End'].includes(e.key)||e.target.tagName==='INPUT')return;
  e.preventDefault();const items=[...menu.querySelectorAll('button:not(:disabled),input')];let index=items.indexOf(document.activeElement);
  index=e.key==='Home'?0:e.key==='End'?items.length-1:(index+(e.key==='ArrowDown'?1:-1)+items.length)%items.length;items[index]?.focus();
 });
 menu.addEventListener('click',e=>{if(e.target.closest('button')&&!e.target.closest('.settings-row')&&menu.matches(':popover-open'))menu.hidePopover();});
}
window.addEventListener('resize',()=>{quickMenus.filter(m=>m.matches(':popover-open')).forEach(positionQuickMenu);});
document.addEventListener('focusin',e=>{for(const menu of quickMenus)if(menu.matches(':popover-open')&&!menu.contains(e.target)&&!triggerOf(menu)?.contains(e.target))menu.hidePopover();});
const closeProjects=()=>{setSidebarCollapsed(true);$('railProject').focus({preventScroll:true});};
$('drawerBackdrop').onclick=closeProjects;

let filteredQuickActions=[],quickIndex=0;
const unavailable=([, ,target])=>typeof target==='string'&&$(target).disabled;
function paintQuickActions(){
 const words=normalize($('commandSearch').value).split(/\s+/);
 filteredQuickActions=quickActions.filter(a=>{const text=normalize(a[0]+' '+a[1]);return words.every(w=>text.includes(w));});quickIndex=0;
 $('commandResults').innerHTML=filteredQuickActions.map((a,i)=>`<button type="button" data-command-index="${i}" ${unavailable(a)?'disabled':''}><span>${esc(a[0])}</span>${a[3]?`<kbd>${esc(a[3])}</kbd>`:''}</button>`).join('')||'<p class="command-empty">Nenhuma ação encontrada.</p>';
 const enabled=[...$('commandResults').querySelectorAll('button:not(:disabled)')];enabled[0]?.classList.add('command-active');
 $('commandResults').querySelectorAll('button').forEach(b=>b.onclick=()=>executeQuickAction(Number(b.dataset.commandIndex)));
}
function executeQuickAction(index){const action=filteredQuickActions[index];if(!action||unavailable(action))return;$('commandDialog').close();const target=action[2];typeof target==='string'?$(target).click():target();}
function openQuickActions(){
 if(state.busy||$('dialog').open)return;closeQuickMenus();$('commandSearch').value='';paintQuickActions();$('commandDialog').showModal();$('commandSearch').focus();
}
$('commandsBtn').onclick=openQuickActions;$('closeCommands').onclick=()=>$('commandDialog').close();$('commandSearch').oninput=paintQuickActions;
$('commandDialog').addEventListener('keydown',e=>{
 if(e.key==='Escape'){e.preventDefault();e.stopPropagation();$('commandDialog').close();return;}
 if(!['ArrowDown','ArrowUp','Enter'].includes(e.key))return;
 const buttons=[...$('commandResults').querySelectorAll('button:not(:disabled)')];if(!buttons.length)return;
 if(e.key==='Enter'){if(e.target!==$('commandSearch'))return;e.preventDefault();buttons[quickIndex]?.click();return;}
 e.preventDefault();quickIndex=(quickIndex+(e.key==='ArrowDown'?1:-1)+buttons.length)%buttons.length;buttons.forEach((b,i)=>b.classList.toggle('command-active',i===quickIndex));buttons[quickIndex].scrollIntoView({block:'nearest'});
});
document.addEventListener('keydown',e=>{
 if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){e.preventDefault();if(!e.repeat)openQuickActions();return;}
 if(e.key==='Escape'&&!$('dialog').open&&!$('commandDialog').open&&!quickMenus.some(m=>m.matches(':popover-open'))&&!document.body.classList.contains('sidebar-collapsed'))closeProjects();
});
if(innerWidth<=1000)setReviewCollapsed(true);

}
