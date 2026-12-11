export const $=id=>document.getElementById(id);
export const ns='http://www.w3.org/2000/svg';
export const state={projects:[],catalog:[],files:[],marks:[],zones:[],project:null,file:null,page:0,mode:'pan',selected:new Set(),view:{x:0,y:0,w:1000,h:700},baseW:1000,baseH:700,limit:200,busy:false};
export const statusNames={pending:'Pendente',confirmed:'Confirmado',rejected:'Excluído'};
export const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

export const quickActions=[];
