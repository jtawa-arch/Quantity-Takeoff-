import { $, state, esc, icon, disciplines, floorName, floorSpan, floorTimes, floorLabel } from './context.js';
import {register,useActions} from './registry.js';
const {api,editTipo}=useActions(["api","editTipo"]);
export function initialize(){
// The range and the times of a floor as the last count has them; a floor without plants counts once.
register({renderSummary,floorTipo:name=>current(counts.floors.find(f=>f.pavimento===name))});
// Counts as the server sent them. Filter, floor buttons, folding and matrix only draw them again.
const empty={items:[],floors:[],out_of_scope:0};
let counts=empty,matrix=false,owner=null;
// Groups opened or closed by the user. Floors and typical floors start open; the floors inside a typical
// floor start closed, since they all have the same plant.
const toggled=new Set(),opened=(key,start)=>toggled.has(key)!==start;
async function renderSummary(){
 const project=state.project;counts=project?await api(`/projects/${project}/quantities`):empty;
 if(project!==state.project)return;
 if(project!==owner){owner=project;toggled.clear();}
 draw();
}
const number=n=>n.toLocaleString('pt-BR');
const counted=items=>items.filter(r=>r.confirmed||r.pending);
const total=items=>({confirmed:items.reduce((n,r)=>n+r.confirmed,0),pending:items.reduce((n,r)=>n+r.pending,0)});
// A floor that repeats in the building (the typical floor, from the 1st to the 10th) shows its plants once.
// The server already multiplies the project totals; here only the floor's own lines are multiplied.
const times=floor=>floor?.repeticoes||1;
const span=floor=>floorSpan(floor?.intervalo);
const scaled=(sum,n)=>({confirmed:sum.confirmed*n,pending:sum.pending*n});
// A typical floor is called by what tells it apart: 'Pavimento tipo 2' is 'Tipo 2'.
const short=name=>floorName(name).replace(/^Pavimento tipo/,'Tipo');
const repeats=floor=>`${span(floor)?`do ${span(floor)} pavimento, `:''}conta ${number(times(floor))} vezes no total`;
const badge=floor=>times(floor)>1?` <span class="badge repeat" title="${esc(floorName(floor.pavimento))}: ${repeats(floor)}">${floorTimes(times(floor),floor.intervalo)}</span>`:'';
// The floors a repeated floor serves, one by one, when its range says which they are: the typical floor
// from the 7th to the 10th serves the 7th, 8th, 9th and 10th. With fewer times than floors, or no range,
// it is not known which ones, and the floor stays as one.
function numbers(floor){
 const r=floor?.intervalo,n=times(floor);
 return r&&n>1&&n===r.ate-r.de+1?Array.from({length:n},(_,i)=>r.de+i):[];
}
// One of them by name, Pavimento 8 (Subsolo 2 below the ground) and, where it stands alone, with its
// typical floor, as the export calls it: Pavimento 8 (Tipo 1).
const storey=(floor,k)=>`${/^sub/i.test(floor.pavimento)?'Subsolo':'Pavimento'} ${k}`;
const alone=(floor,k)=>`${storey(floor,k)} (${short(floor.pavimento)})`;
const each=floor=>numbers(floor).map(k=>storey(floor,k));
// The floors of the building in their sequence, as the filter and the matrix list them: [floor, k, name].
// A typical floor that serves its floors one by one gives one for each, in its place, with k and the name
// of the floor; one also named by a plant of its own says which typical floor it is. The others keep k null.
function building(floors){
 const entries=floors.flatMap(f=>numbers(f).length?numbers(f).map(k=>[f,k]):[[f,null]]);
 const names=entries.map(([f,k])=>k===null?floorName(f.pavimento):storey(f,k));
 return entries.map(([f,k],i)=>[f,k,k!==null&&names.indexOf(names[i])!==names.lastIndexOf(names[i])?alone(f,k):names[i]]);
}
// A number stays with the word before it when a narrow column breaks a name: Pavimento 1 (Tipo 1).
const keep=text=>text.replace(/ (?=\d)/g,'\u00a0');
// What a repeated floor stands for, so that it is not taken for a single floor. When the floors it serves
// are known, each is a button, the one shown pressed, and a line says whose plant it is. Otherwise the range
// in short and, without a range, where to give it.
function served(floor,button){
 const n=times(floor),r=floor.intervalo,them=numbers(floor),one=state.andar;
 const marks=them.length?them.map(k=>`<button type="button" data-andar="${k}" aria-pressed="${one===k}" title="${esc(storey(floor,k))}">${k}º</button>`).join(''):r?`<span>do ${r.de}º ao ${r.ate}º</span>`:'';
 const text=one!==null?`<b>${esc(storey(floor,one))}:</b> a mesma planta do ${esc(floorName(floor.pavimento))}, que vale para os ${number(n)} pavimentos marcados. As quantidades abaixo são só deste pavimento.`:
  `<b>${r||/tipo/i.test(floor.pavimento)?'Pavimento tipo':'Pavimento repetido'}:</b> a mesma planta vale para ${r?`${number(n)} dos pavimentos do ${r.de}º ao ${r.ate}º`:`${number(n)} pavimentos`}. Cada quantidade abaixo é de um pavimento; o total conta ${number(n)} vezes.${r?'':` Para marcar os pavimentos, clique em <b>${esc(button)}</b> e diga de qual a qual.`}`;
 return `<div class="tipo-note">${marks?`<p class="floor-chips" role="group" aria-label="Pavimentos que esta planta atende">${marks}</p>`:''}<p>${text}</p></div>`;
}
const cells=r=>`<td class="num${r.confirmed?'':' zero'}">${number(r.confirmed)}</td><td class="num ${r.pending?'pending':'zero'}">${number(r.pending)}</td>`;
const equipment=r=>r.name?`<span class="item"><i class="dot" style="background:${esc(r.color)}"></i>${esc(r.name)}</span>`:'Sem classificação';
// With more than one discipline, each has a subtotal. A single one heads the whole table.
// Items still without a category have no discipline; they close the list.
function rows(items){
 const groups=new Map();for(const r of counted(items))groups.set(r.discipline||'',[...(groups.get(r.discipline||'')||[]),r]);
 return [...groups].sort(([a],[b])=>!a-!b).map(([discipline,list])=>(discipline&&disciplines().length>1?`<tr><th scope="rowgroup">${esc(discipline)}</th>${cells(total(list))}</tr>`:'')+list.map(r=>`<tr><td>${equipment(r)}</td>${cells(r)}</tr>`).join('')).join('');
}
// A floor shown twice: its own plant and a typical floor that serves it, or two typical floors.
function twice(){
 const seen=new Map();
 for(const f of counts.floors)for(const name of each(f).length?each(f):f.pavimento?[f.pavimento]:[])seen.set(name,[...(seen.get(name)||[]),f]);
 return [...seen].filter(([,from])=>from.length>1).map(([name,from])=>`<p class="scope warn">O ${esc(name)} está ${from.map(f=>f.pavimento===name?'na planta própria':`no ${esc(floorName(f.pavimento))} (${span(f)})`).join(' e ')}: confira para não contar duas vezes.</p>`).join('');
}
// A typical floor that says which floors it serves is a folder, as in the plant list, with its short name
// (Tipo 1): its row has the total of all of them and, open, a row for each floor, which opens on the same
// plant. The other floors close with the whole building, even when folded: that is what goes into the total.
function level(floor){
 const split=each(floor),n=times(floor),open=opened(floor.pavimento,true),none='<tr><td class="muted" colspan="3">Nada contado neste pavimento.</td></tr>';
 const head=(key,name,on,sum,mark='')=>`<tr><th scope="rowgroup"><button type="button" class="fold" data-fold="${esc(key)}" aria-expanded="${on}">${icon('chevron-right')}${esc(name)}</button>${mark}</th>${cells(sum)}</tr>`;
 if(split.length)return `<tbody class="level">${head(floor.pavimento,short(floor.pavimento),open,scaled(total(floor.items),n),badge(floor))}</tbody>`+(open?split.map(name=>{
  const key=`${floor.pavimento}|${name}`,on=opened(key,false);
  return `<tbody class="sub">${head(key,name,on,total(floor.items))}${on?rows(floor.items)||none:''}</tbody>`;
 }).join(''):'');
 const building=n>1?`<tr class="repeat-total"><td>Total de ${number(n)} pavimentos</td>${cells(scaled(total(floor.items),n))}</tr>`:'';
 return `<tbody class="level">${head(floor.pavimento,floorName(floor.pavimento),open,total(floor.items),badge(floor))}${open?rows(floor.items)||none:''}${building}</tbody>`;
}
const heading=()=>esc(disciplines().length===1?disciplines()[0]:'Equipamento');
const foot=(label,items,n=1)=>`<tfoot><tr><th>${esc(label)}</th>${cells(scaled(total(items),n))}</tr></tfoot>`;
const list=(body,label,items,n=1)=>`<table class="quantities"><thead><tr><th>${heading()}</th><th class="num" title="Confirmados">Conf.</th><th class="num" title="Pendentes">Pend.</th></tr></thead>${body}${foot(label,items,n)}</table>`;
// One floor: what its plants have and, when it repeats, one floor above the total of all of them.
function single(floor,label=`Total · ${floorLabel(floor.pavimento,times(floor),floor.intervalo)}`){
 const n=times(floor);
 if(n===1)return list(`<tbody>${rows(floor.items)}</tbody>`,label,floor.items);
 return list(`<tbody>${rows(floor.items)}<tr class="repeat-once"><th>Um pavimento</th>${cells(total(floor.items))}</tr></tbody>`,label,floor.items,n);
}
// Equipment in the rows, the floors of the building in the columns: confirmed, and beside them what is still
// pending. A typical floor that serves its floors one by one has a column for each, all with its plant. Any
// other repeated floor has one column, of one floor, that says how many times it counts. The Total column
// counts every floor as many times as it repeats, as the server does.
function grid(){
 const columns=building(counts.floors),repeated=columns.some(([f,k])=>k===null&&times(f)>1);
 const column=(f,k,name)=>k!==null?`<th class="num" title="${esc(`${storey(f,k)}: planta do ${floorName(f.pavimento)}, do ${span(f)}`)}">${esc(keep(name))}</th>`:
  times(f)>1?`<th class="num" title="${esc(floorName(f.pavimento))}: um pavimento; ${esc(repeats(f))}">${esc(keep(short(f.pavimento)))} <small class="repeat">${floorTimes(times(f),f.intervalo)}</small></th>`:`<th class="num">${esc(keep(floorName(f.pavimento)))}</th>`;
 const cell=r=>r&&(r.confirmed||r.pending)?`<td class="num" title="${number(r.confirmed)} confirmados, ${number(r.pending)} pendentes">${number(r.confirmed)}${r.pending?`<small>+${number(r.pending)}</small>`:''}</td>`:'<td class="num zero">0</td>';
 const line=(name,find)=>`<tr>${name}${columns.map(([f])=>cell(find(f.items))).join('')}${cell(find(counts.items))}</tr>`;
 return `<table class="quantities matrix"><thead><tr><th>${heading()}</th>${columns.map(c=>column(...c)).join('')}<th class="num"${repeated?' title="Os pavimentos repetidos contam as vezes que se repetem"':''}>Total</th></tr></thead><tbody>${counted(counts.items).map(r=>line(`<td>${equipment(r)}</td>`,items=>items.find(i=>i.id===r.id))).join('')}</tbody><tfoot>${line('<th>Total</th>',total)}</tfoot></table>`;
}
function draw(){
 const {items,floors,out_of_scope:hidden}=counts,project=total(items),named=floors.some(f=>f.pavimento);
 if(!floors.some(f=>f.pavimento===state.floor))state.floor=null;
 const all=state.floor===null,chosen=all?null:floors.find(f=>f.pavimento===state.floor),n=times(chosen);
 // A typical floor that serves its floors one by one is seen through one of them, chosen in the filter or
 // in the buttons: the plant of the typical floor, once. With none, or one it no longer serves, its first.
 const them=numbers(chosen);if(!them.includes(state.andar))state.andar=them.length?them[0]:null;
 const one=state.andar!==null;
 const label=f=>floorLabel(f.pavimento,times(f),f.intervalo);
 const repeated=floors.filter(f=>times(f)>1).map(label).join(', ');
 $('confirmedCount').textContent=project.confirmed;$('pendingCount').textContent=project.pending;
 for(const id of ['confirmedCount','pendingCount'])$(id).title=repeated?`Inclui os pavimentos repetidos: ${repeated}`:'';
 // The filter shows up with the first floor. It also limits the export, and the export menu says so.
 const scope=all?named?'todos os pavimentos':'todas as plantas':one?alone(chosen,state.andar):label(chosen);
 $('floorBar').hidden=!named;$('floorScope').textContent=scope+(all&&named&&matrix?' · confirmados +pendentes':'');
 // The filter lists the floors of the building, those of a typical floor one by one. The other repeated
 // floors say which floors they stand for, so they are not taken for one floor.
 $('floorFilter').innerHTML='<option value="*">Todos os pavimentos</option>'+building(floors).map(([f,k,name])=>`<option value="${esc(k===null?f.pavimento:`${f.pavimento}|${k}`)}" data-floor="${esc(f.pavimento)}"${k===null?'':` data-andar="${k}"`}${f.pavimento===state.floor&&state.andar===k?' selected':''}>${esc(k===null?label(f):name)}</option>`).join('');
 $('matrixBtn').disabled=!all;$('matrixBtn').setAttribute('aria-pressed',String(all&&matrix));
 // Only a named floor repeats. The button shows how many times the chosen one counts: one of the floors of a
 // typical floor counts once, and there the button changes the typical floor.
 const shownTimes=one?1:n,repeat=$('repeatBtn');
 repeat.disabled=!state.floor;repeat.textContent=`×${number(shownTimes)}`;repeat.setAttribute('aria-pressed',String(shownTimes>1));repeat.setAttribute('aria-label',`Repetições do pavimento: ${shownTimes}`);
 repeat.title=all?'Pavimento tipo: escolha um pavimento no filtro para dizer de qual a qual pavimento ele vale':!state.floor?'Plantas sem pavimento contam uma vez':
  one?`${storey(chosen,state.andar)} conta uma vez: é um dos pavimentos do ${floorName(state.floor)}, do ${span(chosen)}. Clique para mudar o tipo ou ler na planta`:`${floorName(state.floor)} ${n>1?repeats(chosen):'conta uma vez no total'}. Clique para mudar ou ler na planta`;
 $('exportScope').hidden=!named;$('exportScope').textContent=all?'Exporta todos os pavimentos, com uma seção para cada um.'+(repeated?' Os repetidos saem multiplicados, cada um também na sua aba.':''):`Exporta só ${scope}, conforme o filtro de Quantidades.`;
 const shown=all?items:chosen.items;
 const note=hidden?`<p class="scope">${number(hidden)} ${hidden===1?'marcação de outra disciplina continua guardada':'marcações de outras disciplinas continuam guardadas'}, fora desta tela.</p>`:'';
 $('summary').innerHTML=(chosen&&n>1?served(chosen,`×${number(n)}`):'')+(!state.project?'<p class="table-empty">Crie um projeto e importe uma planta para começar a contagem.</p>':
  !counted(shown).length?`<p class="table-empty">Nenhum item contado ${all?'neste projeto':'neste pavimento'}. Use Marcar ou Levantamento automático, acima da planta.</p>`:
  one?list(`<tbody>${rows(shown)}</tbody>`,`Total · ${storey(chosen,state.andar)}`,shown):
  !all?single(chosen):
  !named?list(`<tbody>${rows(shown)}</tbody>`,'Total do projeto',shown):
  matrix?grid():twice()+list(floors.map(level).join(''),'Total do projeto',shown))+note;
}
// The range and the times of a floor, as the dialog opens them.
const current=floor=>({repeticoes:times(floor),intervalo:floor?.intervalo||null});
// Each option carries its floor and, for the floors of a typical floor, which one it is.
$('floorFilter').onchange=()=>{const {floor,andar}=$('floorFilter').selectedOptions[0]?.dataset||{};state.floor=floor??null;state.andar=andar?Number(andar):null;draw();};
$('matrixBtn').onclick=()=>{matrix=!matrix;draw();};
// From which floor to which the chosen one goes, and how many times it counts; 1 counts it once again.
$('repeatBtn').onclick=()=>{const name=state.floor;if(name)editTipo(name,current(counts.floors.find(f=>f.pavimento===name)));};
// The floor buttons and the folding of the list keep the focus where it was.
$('summary').onclick=e=>{
 const chip=e.target.closest('[data-andar]');
 if(chip){const k=chip.dataset.andar;state.andar=k?Number(k):null;draw();$('summary').querySelector(`[data-andar="${k}"]`)?.focus();return;}
 const key=e.target.closest('[data-fold]')?.dataset.fold;if(key===undefined)return;
 if(!toggled.delete(key))toggled.add(key);
 draw();$('summary').querySelector(`[data-fold="${CSS.escape(key)}"]`).focus();
};

}
