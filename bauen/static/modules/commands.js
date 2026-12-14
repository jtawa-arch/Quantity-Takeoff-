import { $, state, esc, equipmentOptions, quickActions } from './context.js';
import {register,useActions} from './registry.js';
const {activeCategory,modal,normalize,renderCatalog,setReviewCollapsed,setSidebarCollapsed,toast}=useActions(["activeCategory", "modal", "normalize", "renderCatalog", "setReviewCollapsed", "setSidebarCollapsed", "toast"]);
export function initialize(){
register({closeQuickMenus,executeQuickAction,openQuickActions,paintQuickActions,positionQuickMenu});
'use strict';
// Every quick action delegates to an existing, tested application control.
quickActions.push(...[
 ['Projetos e arquivos','Abrir projeto planta importar','railProject',''],
 ['Importar planta','Arquivo PDF CAD DWG DXF','uploadBtn',''],
 ['Novo projeto','Criar levantamento','newProject',''],
 ['Marcar equipamentos','Contagem manual adicionar ponto','railManual','C'],
 ['Buscar símbolos iguais','Quantificar automaticamente reconhecimento amostra','autoBtn',''],
 ['Levantamento automático','Contar sozinho legenda agentes revisar resumo desfazer','surveyBtn',''],
 ['Quantidades e ocorrências','Resultados totais revisão','railReview',''],
 ['Biblioteca de símbolos','Modelos amostras ensinadas','symbolsBtn',''],
 ['Validar textos','Nomenclaturas TM AP conferência','textBtn',''],
 ['Trocar equipamento ativo','Catálogo categoria','equipmentBtn',''],
 ['Cadastrar equipamento','Adicionar categoria catálogo','newCategory',''],
 ['Acervo de pranchas','Biblioteca plantas técnicas PDF','sheetsBtn',''],
 ['Referências de símbolos','Legendas simbologia','referencesBtn',''],
 ['Salvar projeto','Gravar','saveBtn','Ctrl S'],
 ['Exportar Excel','Baixar planilha XLSX quantitativo','exportBtn',''],
 ['Exportar JSON','Baixar dados','jsonBtn',''],
 ['Histórico de alterações','Auditoria eventos','historyBtn',''],
 ['Desfazer alteração','Voltar','undoManual','Ctrl Z'],
 ['Refazer alteração','Repetir','redoManual','Ctrl Y'],
 ['Modo foco','Ampliar PDF tela painéis','focusBtn',''],
 ['Informações do arquivo','Detalhes critérios SHA','infoBtn',''],
 ['Piloto de aprendizado','IA exemplos positivos negativos','pilotBtn',''],
 ['Ajuda e atalhos','Como usar instruções','helpBtn','']
]);
const quickMenus=[...document.querySelectorAll('.quick-menu')];
function closeQuickMenus(){for(const menu of quickMenus)if(menu.matches(':popover-open'))menu.hidePopover();}
// The menu of a plant has one trigger per plant and keeps the one in use; the others have a single trigger.
const triggerOf=menu=>menu.trigger||document.querySelector(`[popovertarget="${menu.id}"]`);
function positionQuickMenu(menu){
 const trigger=triggerOf(menu);if(!trigger)return;
 const rect=trigger.getBoundingClientRect(),w=menu.offsetWidth;
 const left=Math.max(8,Math.min(innerWidth-w-8,menu.id==='toolsMenu'?rect.left:rect.right-w));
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
$('closeProjects').onclick=$('drawerBackdrop').onclick=()=>{setSidebarCollapsed(true);$('sidebarToggle').focus({preventScroll:true});};
// Select the equipment without having to keep the project drawer open.
$('equipmentBtn').onclick=()=>{
 if(!state.catalog.length){toast('Aguarde o catálogo carregar.');return;}
 modal('Equipamento ativo',`<label>Equipamento<select id="chooseEquipment">${equipmentOptions(activeCategory()?.id)}</select></label>`,async()=>{renderCatalog($('chooseEquipment').value);toast('Equipamento ativo atualizado.');},'Usar equipamento');
};

let filteredQuickActions=[],quickIndex=0;
function paintQuickActions(){
 const q=normalize($('commandSearch').value);
 filteredQuickActions=quickActions.filter(a=>normalize(a[0]+' '+a[1]).includes(q));quickIndex=0;
 $('commandResults').innerHTML=filteredQuickActions.map((a,i)=>`<button type="button" data-command-index="${i}" ${$(a[2]).disabled?'disabled':''}><span>${esc(a[0])}</span>${a[3]?`<kbd>${esc(a[3])}</kbd>`:''}</button>`).join('')||'<p class="command-empty">Nenhuma ação encontrada.</p>';
 const enabled=[...$('commandResults').querySelectorAll('button:not(:disabled)')];enabled[0]?.classList.add('command-active');
 $('commandResults').querySelectorAll('button').forEach(b=>b.onclick=()=>executeQuickAction(Number(b.dataset.commandIndex)));
}
function executeQuickAction(index){const action=filteredQuickActions[index];if(!action||$(action[2]).disabled)return;$('commandDialog').close();$(action[2]).click();}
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
 if(e.key==='Escape'&&!$('dialog').open&&!$('commandDialog').open&&!quickMenus.some(m=>m.matches(':popover-open'))&&!document.body.classList.contains('sidebar-collapsed')){setSidebarCollapsed(true);$('sidebarToggle').focus({preventScroll:true});}
});
if(innerWidth<=1000)setReviewCollapsed(true);

}
