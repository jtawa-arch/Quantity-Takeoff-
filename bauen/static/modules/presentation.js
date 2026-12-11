import {$,state} from './context.js';
import {register,useActions} from './registry.js';
const {setFocus,reflowViewer,toast}=useActions(['setFocus','reflowViewer','toast']);
export function initialize(){
 let active=false, previousFocus=false, ownsFullscreen=false;
 function finish(){if(!active)return;active=false;ownsFullscreen=false;document.body.classList.remove('presentation-mode');$('presentationBtn').setAttribute('aria-pressed','false');$('presentationBtn').title='Tela cheia de apresentação';setFocus(previousFocus);requestAnimationFrame(reflowViewer);}
 async function togglePresentation(){
  if(active){if(ownsFullscreen&&document.fullscreenElement){try{await document.exitFullscreen();}catch{}}finish();return;}
  if(state.busy)return;previousFocus=document.body.classList.contains('focus-mode');active=true;setFocus(true);document.body.classList.add('presentation-mode');$('presentationBtn').setAttribute('aria-pressed','true');$('presentationBtn').title='Sair da apresentação (Esc)';
  try{if(!document.fullscreenElement&&document.documentElement.requestFullscreen){await document.documentElement.requestFullscreen();ownsFullscreen=true;}}catch{toast('Tela cheia do navegador indisponível; modo apresentação interno ativo.');}
  requestAnimationFrame(reflowViewer);
 }
 $('presentationBtn').onclick=togglePresentation;
 document.addEventListener('fullscreenchange',()=>{if(active&&ownsFullscreen&&!document.fullscreenElement)finish();});
 document.addEventListener('keydown',e=>{if(active&&e.key==='Escape'&&!$('dialog').open&&!$('commandDialog').open&&!document.querySelector('.quick-menu:popover-open')){e.preventDefault();e.stopImmediatePropagation();togglePresentation();}},true);
 register({togglePresentation});
}
