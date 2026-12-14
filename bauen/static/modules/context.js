export const $=id=>document.getElementById(id);
export const ns='http://www.w3.org/2000/svg';
export const state={projects:[],catalog:[],files:[],marks:[],zones:[],project:null,file:null,page:0,floor:null,mode:'pan',selected:new Set(),found:null,view:{x:0,y:0,w:1000,h:700},baseW:1000,baseH:700,limit:200,busy:false};
export const statusNames={pending:'Pendente',confirmed:'Confirmado',rejected:'Excluído'};
// Badge colour of each state; excluded items stay neutral.
export const statusTone={pending:'warning',confirmed:'success',rejected:''};
// Lucide symbol declared once in the template.
export const icon=name=>`<svg class="i" aria-hidden="true"><use href="#i-${name}"/></svg>`;
export const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
// Similarity as a whole percentage. Rounded down: the screen never promises more than the search found.
export const percent=score=>Math.floor((score||0)*100+1e-6);
export const count=(n,one,many)=>`${n.toLocaleString('pt-BR')} ${n===1?one:many}`;
// state.floor: the floor shown in the quantities and exported. null is all of them; '' is the plants without one.
export const floorName=name=>name||'Sem pavimento';
// What the automatic survey decided stays with the occurrence. A rejected one is kept only to be checked.
export const refused=m=>m.status==='rejected'&&m.attrs?.survey?.acao==='rejeitar';
export const toReview=m=>m.status==='pending'&&m.attrs?.survey?.acao==='revisar';
// Search sensitivity, confidence threshold and who runs each stage belong to the project.
export const settings=()=>state.projects.find(p=>p.id===state.project)?.settings||{sensitivity:.86,threshold:.9,contador:'regras',validador:'regras',confirmador:'regras',agente_segundos:120,agente_usd:1};
// The server lists only the disciplines in use. The name is enough while there is just one.
export const disciplines=()=>[...new Set(state.catalog.map(c=>c.discipline))];
export const equipmentName=c=>disciplines().length>1?`${c.discipline} · ${c.name}`:c.name;
export const equipmentOptions=selected=>state.catalog.map(c=>`<option value="${esc(c.id)}"${c.id===selected?' selected':''}>${esc(equipmentName(c))}</option>`).join('');

export const quickActions=[];
