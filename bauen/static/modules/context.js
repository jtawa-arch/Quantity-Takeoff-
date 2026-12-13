export const $=id=>document.getElementById(id);
export const ns='http://www.w3.org/2000/svg';
export const state={projects:[],catalog:[],files:[],marks:[],zones:[],project:null,file:null,page:0,mode:'pan',selected:new Set(),view:{x:0,y:0,w:1000,h:700},baseW:1000,baseH:700,limit:200,busy:false};
export const statusNames={pending:'Pendente',confirmed:'Confirmado',rejected:'Excluído'};
// Badge colour of each state; excluded items stay neutral.
export const statusTone={pending:'warning',confirmed:'success',rejected:''};
// Lucide symbol declared once in the template.
export const icon=name=>`<svg class="i" aria-hidden="true"><use href="#i-${name}"/></svg>`;
export const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
// The server lists only the disciplines in use. The name is enough while there is just one.
export const disciplines=()=>[...new Set(state.catalog.map(c=>c.discipline))];
export const equipmentName=c=>disciplines().length>1?`${c.discipline} · ${c.name}`:c.name;
export const equipmentOptions=selected=>state.catalog.map(c=>`<option value="${esc(c.id)}"${c.id===selected?' selected':''}>${esc(equipmentName(c))}</option>`).join('');

export const quickActions=[];
