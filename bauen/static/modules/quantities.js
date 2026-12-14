import { $, state, esc, icon, disciplines, floorName } from './context.js';
import {register,useActions} from './registry.js';
const {api}=useActions(["api"]);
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
const cells=r=>`<td class="num${r.confirmed?'':' zero'}">${number(r.confirmed)}</td><td class="num ${r.pending?'pending':'zero'}">${number(r.pending)}</td>`;
const equipment=r=>r.name?`<span class="item"><i class="dot" style="background:${esc(r.color)}"></i>${esc(r.name)}</span>`:'Sem classificação';
// With more than one discipline, each has a subtotal. A single one heads the whole table.
// Items still without a category have no discipline; they close the list.
function rows(items){
 const groups=new Map();for(const r of counted(items))groups.set(r.discipline||'',[...(groups.get(r.discipline||'')||[]),r]);
 return [...groups].sort(([a],[b])=>!a-!b).map(([discipline,list])=>(discipline&&disciplines().length>1?`<tr><th scope="rowgroup">${esc(discipline)}</th>${cells(total(list))}</tr>`:'')+list.map(r=>`<tr><td>${equipment(r)}</td>${cells(r)}</tr>`).join('')).join('');
}
function level(floor){
 const open=!folded.has(floor.pavimento);
 return `<tbody class="level"><tr><th scope="rowgroup"><button type="button" class="fold" data-fold="${esc(floor.pavimento)}" aria-expanded="${open}">${icon('chevron-right')}${esc(floorName(floor.pavimento))}</button></th>${cells(total(floor.items))}</tr>${open?rows(floor.items)||'<tr><td class="muted" colspan="3">Nada contado neste pavimento.</td></tr>':''}</tbody>`;
}
const heading=()=>esc(disciplines().length===1?disciplines()[0]:'Equipamento');
const foot=(label,items)=>`<tfoot><tr><th>${esc(label)}</th>${cells(total(items))}</tr></tfoot>`;
const list=(body,label,items)=>`<table class="quantities"><thead><tr><th>${heading()}</th><th class="num" title="Confirmados">Conf.</th><th class="num" title="Pendentes">Pend.</th></tr></thead>${body}${foot(label,items)}</table>`;
// Equipment in the rows, floors in the columns: confirmed, and beside them what is still pending.
function grid(){
 const column=name=>esc(floorName(name)).replace(/ (?=\d+$)/,'\u00a0');
 const cell=r=>r&&(r.confirmed||r.pending)?`<td class="num" title="${number(r.confirmed)} confirmados, ${number(r.pending)} pendentes">${number(r.confirmed)}${r.pending?`<small>+${number(r.pending)}</small>`:''}</td>`:'<td class="num zero">0</td>';
 const line=(name,find)=>`<tr>${name}${counts.floors.map(f=>cell(find(f.items))).join('')}${cell(find(counts.items))}</tr>`;
 return `<table class="quantities matrix"><thead><tr><th>${heading()}</th>${counts.floors.map(f=>`<th class="num">${column(f.pavimento)}</th>`).join('')}<th class="num">Total</th></tr></thead><tbody>${counted(counts.items).map(r=>line(`<td>${equipment(r)}</td>`,items=>items.find(i=>i.id===r.id))).join('')}</tbody><tfoot>${line('<th>Total</th>',total)}</tfoot></table>`;
}
function draw(){
 const {items,floors,out_of_scope:hidden}=counts,project=total(items),named=floors.some(f=>f.pavimento);
 if(!floors.some(f=>f.pavimento===state.floor))state.floor=null;
 $('confirmedCount').textContent=project.confirmed;$('pendingCount').textContent=project.pending;
 // The filter shows up with the first floor. It also limits the export, and the export menu says so.
 const all=state.floor===null,scope=all?named?'todos os pavimentos':'todas as plantas':floorName(state.floor);
 $('floorBar').hidden=!named;$('floorScope').textContent=scope+(all&&named&&matrix?' · confirmados +pendentes':'');
 $('floorFilter').innerHTML='<option value="*">Todos os pavimentos</option>'+floors.map(f=>`<option value="${esc(f.pavimento)}"${f.pavimento===state.floor?' selected':''}>${esc(floorName(f.pavimento))}</option>`).join('');
 $('matrixBtn').disabled=!all;$('matrixBtn').setAttribute('aria-pressed',String(all&&matrix));
 $('exportScope').hidden=!named;$('exportScope').textContent=all?'Exporta todos os pavimentos, com uma seção para cada um.':`Exporta só ${scope}, conforme o filtro de Quantidades.`;
 const shown=all?items:floors.find(f=>f.pavimento===state.floor).items;
 const note=hidden?`<p class="scope">${number(hidden)} ${hidden===1?'marcação de outra disciplina continua guardada':'marcações de outras disciplinas continuam guardadas'}, fora desta tela.</p>`:'';
 $('summary').innerHTML=(!state.project?'<p class="table-empty">Crie um projeto e importe uma planta para começar a contagem.</p>':
  !counted(shown).length?`<p class="table-empty">Nenhum item contado ${all?'neste projeto':'neste pavimento'}. Use Marcar, acima da planta, ou faça uma busca automática.</p>`:
  !all?list(`<tbody>${rows(shown)}</tbody>`,'Total · '+scope,shown):
  !named?list(`<tbody>${rows(shown)}</tbody>`,'Total do projeto',shown):
  matrix?grid():list(floors.map(level).join(''),'Total do projeto',shown))+note;
}
$('floorFilter').onchange=()=>{const value=$('floorFilter').value;state.floor=value==='*'?null:value;draw();};
$('matrixBtn').onclick=()=>{matrix=!matrix;draw();};
$('summary').onclick=e=>{
 const floor=e.target.closest('[data-fold]')?.dataset.fold;if(floor===undefined)return;
 if(!folded.delete(floor))folded.add(floor);
 draw();$('summary').querySelector(`[data-fold="${CSS.escape(floor)}"]`).focus();
};

}
