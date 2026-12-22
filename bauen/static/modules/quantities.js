import { $, state, esc, icon, disciplines, floorName } from './context.js';
import {register,useActions} from './registry.js';
const {api,modal,toast}=useActions(["api","modal","toast"]);
export function initialize(){
register({renderSummary});
// Counts as the server sent them. Filter, folding and matrix only draw them again.
const empty={items:[],floors:[],out_of_scope:0};
let counts=empty,matrix=false,owner=null;
const folded=new Set();
async function renderSummary(){
 const project=state.project;counts=project?await api(`/projects/${project}/quantities`):empty;
 if(project!==state.project)return;
 if(project!==owner){owner=project;folded.clear();}
 draw();
}
const number=n=>n.toLocaleString('pt-BR');
const counted=items=>items.filter(r=>r.confirmed||r.pending);
const total=items=>({confirmed:items.reduce((n,r)=>n+r.confirmed,0),pending:items.reduce((n,r)=>n+r.pending,0)});
// A floor that repeats in the building (the typical floor, 12 times) shows its plants once.
// The server already multiplies the project totals; here only the floor's own lines are multiplied.
const times=floor=>floor?.repeticoes||1;
const scaled=(sum,n)=>({confirmed:sum.confirmed*n,pending:sum.pending*n});
const badge=floor=>times(floor)>1?` <span class="badge repeat" title="Este pavimento se repete ${number(times(floor))} vezes no prédio">×${number(times(floor))}</span>`:'';
const cells=r=>`<td class="num${r.confirmed?'':' zero'}">${number(r.confirmed)}</td><td class="num ${r.pending?'pending':'zero'}">${number(r.pending)}</td>`;
const equipment=r=>r.name?`<span class="item"><i class="dot" style="background:${esc(r.color)}"></i>${esc(r.name)}</span>`:'Sem classificação';
// With more than one discipline, each has a subtotal. A single one heads the whole table.
// Items still without a category have no discipline; they close the list.
function rows(items){
 const groups=new Map();for(const r of counted(items))groups.set(r.discipline||'',[...(groups.get(r.discipline||'')||[]),r]);
 return [...groups].sort(([a],[b])=>!a-!b).map(([discipline,list])=>(discipline&&disciplines().length>1?`<tr><th scope="rowgroup">${esc(discipline)}</th>${cells(total(list))}</tr>`:'')+list.map(r=>`<tr><td>${equipment(r)}</td>${cells(r)}</tr>`).join('')).join('');
}
// A repeated floor closes with the whole building, even when folded: that is what goes into the total.
function level(floor){
 const open=!folded.has(floor.pavimento),n=times(floor);
 const building=n>1?`<tr class="repeat-total"><td>Total de ${number(n)} pavimentos</td>${cells(scaled(total(floor.items),n))}</tr>`:'';
 return `<tbody class="level"><tr><th scope="rowgroup"><button type="button" class="fold" data-fold="${esc(floor.pavimento)}" aria-expanded="${open}">${icon('chevron-right')}${esc(floorName(floor.pavimento))}</button>${badge(floor)}</th>${cells(total(floor.items))}</tr>${open?rows(floor.items)||'<tr><td class="muted" colspan="3">Nada contado neste pavimento.</td></tr>':''}${building}</tbody>`;
}
const heading=()=>esc(disciplines().length===1?disciplines()[0]:'Equipamento');
const foot=(label,items,n=1)=>`<tfoot><tr><th>${esc(label)}</th>${cells(scaled(total(items),n))}</tr></tfoot>`;
const list=(body,label,items,n=1)=>`<table class="quantities"><thead><tr><th>${heading()}</th><th class="num" title="Confirmados">Conf.</th><th class="num" title="Pendentes">Pend.</th></tr></thead>${body}${foot(label,items,n)}</table>`;
// One floor: what its plants have and, when it repeats, one floor above the total of all of them.
function single(floor){
 const n=times(floor),label='Total · '+floorName(floor.pavimento);
 if(n===1)return list(`<tbody>${rows(floor.items)}</tbody>`,label,floor.items);
 return list(`<tbody>${rows(floor.items)}<tr class="repeat-once"><th>Um pavimento</th>${cells(total(floor.items))}</tr></tbody>`,`${label} ×${number(n)}`,floor.items,n);
}
// Equipment in the rows, floors in the columns: confirmed, and beside them what is still pending.
// A column shows one floor; the Total column counts the repeated floors as many times as they repeat.
function grid(){
 const column=f=>esc(floorName(f.pavimento)).replace(/ (?=\d+$)/,'\u00a0')+(times(f)>1?` <small class="repeat">×${number(times(f))}</small>`:'');
 const cell=r=>r&&(r.confirmed||r.pending)?`<td class="num" title="${number(r.confirmed)} confirmados, ${number(r.pending)} pendentes">${number(r.confirmed)}${r.pending?`<small>+${number(r.pending)}</small>`:''}</td>`:'<td class="num zero">0</td>';
 const line=(name,find)=>`<tr>${name}${counts.floors.map(f=>cell(find(f.items))).join('')}${cell(find(counts.items))}</tr>`;
 const repeated=counts.floors.some(f=>times(f)>1);
 return `<table class="quantities matrix"><thead><tr><th>${heading()}</th>${counts.floors.map(f=>`<th class="num"${times(f)>1?` title="Um pavimento; no total, ${number(times(f))} vezes"`:''}>${column(f)}</th>`).join('')}<th class="num"${repeated?' title="Os pavimentos repetidos contam as vezes que se repetem"':''}>Total</th></tr></thead><tbody>${counted(counts.items).map(r=>line(`<td>${equipment(r)}</td>`,items=>items.find(i=>i.id===r.id))).join('')}</tbody><tfoot>${line('<th>Total</th>',total)}</tfoot></table>`;
}
function draw(){
 const {items,floors,out_of_scope:hidden}=counts,project=total(items),named=floors.some(f=>f.pavimento);
 if(!floors.some(f=>f.pavimento===state.floor))state.floor=null;
 const all=state.floor===null,chosen=all?null:floors.find(f=>f.pavimento===state.floor),n=times(chosen);
 const repeated=floors.filter(f=>times(f)>1).map(f=>`${floorName(f.pavimento)} ×${number(times(f))}`).join(', ');
 $('confirmedCount').textContent=project.confirmed;$('pendingCount').textContent=project.pending;
 for(const id of ['confirmedCount','pendingCount'])$(id).title=repeated?`Inclui os pavimentos repetidos: ${repeated}`:'';
 // The filter shows up with the first floor. It also limits the export, and the export menu says so.
 const scope=all?named?'todos os pavimentos':'todas as plantas':floorName(state.floor)+(n>1?` ×${number(n)}`:'');
 $('floorBar').hidden=!named;$('floorScope').textContent=scope+(all&&named&&matrix?' · confirmados +pendentes':'');
 $('floorFilter').innerHTML='<option value="*">Todos os pavimentos</option>'+floors.map(f=>`<option value="${esc(f.pavimento)}"${f.pavimento===state.floor?' selected':''}>${esc(floorName(f.pavimento))}</option>`).join('');
 $('matrixBtn').disabled=!all;$('matrixBtn').setAttribute('aria-pressed',String(all&&matrix));
 // Only a named floor repeats. The button shows how many times the chosen one counts.
 const repeat=$('repeatBtn');repeat.disabled=!state.floor;repeat.textContent=`×${number(n)}`;repeat.setAttribute('aria-pressed',String(n>1));repeat.setAttribute('aria-label',`Repetições do pavimento: ${n}`);
 repeat.title=all?'Repetições: escolha um pavimento no filtro para dizer quantas vezes ele se repete no prédio':!state.floor?'Plantas sem pavimento contam uma vez':`${floorName(state.floor)} conta ${n>1?number(n)+' vezes':'uma vez'} no total. Clique para mudar`;
 $('exportScope').hidden=!named;$('exportScope').textContent=all?'Exporta todos os pavimentos, com uma seção para cada um.'+(repeated?' Os repetidos saem multiplicados.':''):`Exporta só ${scope}, conforme o filtro de Quantidades.`;
 const shown=all?items:chosen.items;
 const note=hidden?`<p class="scope">${number(hidden)} ${hidden===1?'marcação de outra disciplina continua guardada':'marcações de outras disciplinas continuam guardadas'}, fora desta tela.</p>`:'';
 $('summary').innerHTML=(!state.project?'<p class="table-empty">Crie um projeto e importe uma planta para começar a contagem.</p>':
  !counted(shown).length?`<p class="table-empty">Nenhum item contado ${all?'neste projeto':'neste pavimento'}. Use Marcar ou Levantamento automático, acima da planta.</p>`:
  !all?single(chosen):
  !named?list(`<tbody>${rows(shown)}</tbody>`,'Total do projeto',shown):
  matrix?grid():list(floors.map(level).join(''),'Total do projeto',shown))+note;
}
$('floorFilter').onchange=()=>{const value=$('floorFilter').value;state.floor=value==='*'?null:value;draw();};
$('matrixBtn').onclick=()=>{matrix=!matrix;draw();};
// How many times the chosen floor repeats in the building; 1 counts it once again.
$('repeatBtn').onclick=()=>{
 const name=state.floor;if(!name)return;
 modal('Repetições do pavimento',`<p><b>${esc(floorName(name))}</b></p><label>Quantas vezes este pavimento se repete no prédio?<input id="floorRepeat" type="number" min="1" max="999" step="1" value="${times(counts.floors.find(f=>f.pavimento===name))}" required></label><p class="muted">Na tela do pavimento, a planta continua contando uma vez. No total do projeto, na matriz e na exportação, as quantidades dele são multiplicadas. Use 1 para contar uma vez.</p>`,async()=>{
  const saved=await api(`/projects/${state.project}/floors`,{method:'PATCH',body:JSON.stringify({pavimento:name,repeticoes:Number($('floorRepeat').value)})});
  await renderSummary();
  toast(`${floorName(saved.pavimento)}: ${saved.repeticoes>1?`conta ${number(saved.repeticoes)} vezes no total`:'conta uma vez'}.`);
 });
 $('floorRepeat').select();
};
$('summary').onclick=e=>{
 const floor=e.target.closest('[data-fold]')?.dataset.fold;if(floor===undefined)return;
 if(!folded.delete(floor))folded.add(floor);
 draw();$('summary').querySelector(`[data-fold="${CSS.escape(floor)}"]`).focus();
};

}
