// Isolated module startup/handler test with a minimal DOM double. No browser.
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
import {createRequire} from 'node:module';
const require=createRequire(import.meta.url),elements=new Map(),listeners=new Map();
class Classes{
 constructor(){this.values=new Set();}
 add(...v){v.forEach(x=>this.values.add(x));}remove(...v){v.forEach(x=>this.values.delete(x));}
 contains(v){return this.values.has(v);}toggle(v,on=!this.contains(v)){on?this.add(v):this.remove(v);return on;}
}
class Element{
 constructor(tag='div'){this.tagName=tag.toUpperCase();this.style={setProperty(){}};this.classList=new Classes();this.dataset={};this.attrs={};this.children=[];this.clientWidth=1000;this.clientHeight=700;this.value='';this.checked=true;this.disabled=false;this.hidden=false;this.open=false;}
 set id(v){this._id=v;elements.set(v,this);}get id(){return this._id;}
 set innerHTML(html){this.html=html;for(const match of html.matchAll(/\bid="([^"]+)"/g)){if(!elements.has(match[1])){const child=new Element();child.id=match[1];}}}
 get innerHTML(){return this.html||'';}
 addEventListener(type,fn){(this.events??={})[type]=fn;}
 setAttribute(k,v){this.attrs[k]=v;}removeAttribute(k){delete this.attrs[k];}getAttribute(k){return this.attrs[k];}
 querySelectorAll(){return [];}querySelector(){return new Element();}
 append(...nodes){this.children.push(...nodes);}before(){}after(){}replaceChildren(...nodes){this.children=nodes;}remove(){}
 getBoundingClientRect(){return {x:0,y:0,left:0,right:1000,top:0,bottom:700,width:1000,height:700};}
 getScreenCTM(){return {a:1,b:0,inverse(){return this;}};}
 scrollIntoView(){}scrollTo(){}focus(){}matches(){return false;}contains(){return false;}
 showModal(){this.open=true;}close(){this.open=false;}showPopover(){}hidePopover(){}
 click(){return this.onclick?.({preventDefault(){},target:this});}
}
const html=fs.readFileSync(new URL('../bauen/templates/index.html',import.meta.url),'utf8');
for(const m of html.matchAll(/\bid="([^"]+)"/g)){const e=new Element();e.id=m[1];}
const modes=['pan','count','select'].map(mode=>{const e=new Element('button');e.dataset.mode=mode;return e;});
const body=new Element(),docElement=new Element();
globalThis.document={body,documentElement:docElement,activeElement:null,
 getElementById:id=>elements.get(id)||null,createElement:tag=>new Element(tag),
 createElementNS:(ns,tag)=>new Element(tag),createDocumentFragment:()=>new Element(),
 querySelector:selector=>selector==='.canvas-workbench'?elements.get('viewer'):new Element(),
 querySelectorAll:selector=>selector==='[data-mode]'?modes:[],
 addEventListener:(type,fn)=>listeners.set('document:'+type,fn)};
globalThis.window=globalThis;globalThis.innerWidth=1440;globalThis.innerHeight=1000;
globalThis.addEventListener=(type,fn)=>listeners.set(type,fn);
globalThis.dispatchEvent=e=>listeners.get(e.type)?.(e);
globalThis.localStorage=globalThis.sessionStorage={getItem(){return null;},setItem(){},removeItem(){}};
globalThis.MutationObserver=class{observe(){}};
globalThis.ResizeObserver=class{observe(){}};
globalThis.requestAnimationFrame=()=>1;
globalThis.BauenMarkers=require('../bauen/static/markers.js');
const errors=[],calls=[];
const data={projects:[{id:'project',name:'Module test'}],catalog:[{id:'SDAI-001',discipline:'SDAI',name:'Detector',color:'#1267ff'}],files:[{id:'file',name:'Test.pdf',kind:'pdf',status:'ready',metadata:{pages:[{index:0,name:'Page',width:600,height:400}],layers:[]}}]};
globalThis.fetch=async url=>{calls.push(url);const body=url.endsWith('/projects')?data.projects:url.endsWith('/catalog')?data.catalog:url.endsWith('/files')?data.files:[];return {ok:true,json:async()=>body};};
process.on('unhandledRejection',e=>errors.push(e));
await import(pathToFileURL(new URL('../bauen/static/app.js',import.meta.url).pathname));
for(let i=0;i<12;i++)await new Promise(r=>setImmediate(r));
assert.deepEqual(errors,[]);assert.equal(elements.get('toast').textContent,undefined);
assert.equal(Bauen.state.file.id,'file');assert.equal(Bauen.state.busy,false);
assert.equal(elements.get('drawing').attrs.href,'/api/v1/files/file/pages/0/drawing');
assert.equal(typeof Bauen.taskRequest,'function');assert.ok(elements.get('taskPanel'));
assert.equal(elements.get('symbolTextBtn').textContent,'Símbolo + texto · TM1/TM2');
assert.ok(calls.includes('/api/v1/files/file/marks'));
assert.equal(typeof modes[1].onclick,'function');
await modes[1].click();assert.equal(Bauen.state.mode,'count');
assert.equal(elements.get('manualBar').hidden,false);
Bauen.mode('pan');assert.equal(Bauen.state.mode,'pan');
// Workspace regression: open another sheet, preserve page/zoom, close without deletion.
data.files[0].metadata.pages.push({index:1,name:'Page 2',width:600,height:400});
data.files.push({...data.files[0],id:'file2',name:'Other.pdf'});
Bauen.state.files=data.files;
Bauen.state.page=1;Bauen.loadPage();Bauen.state.view={x:100,y:80,w:300,h:200};Bauen.applyView();
await Bauen.openSheet('file2');assert.equal(Bauen.state.file.id,'file2');
assert.match(elements.get('sheetTabs').innerHTML,/Other.pdf/);
await Bauen.openSheet('file');assert.equal(Bauen.state.page,1);assert.equal(Bauen.state.view.w,300);assert.equal(Bauen.state.view.x,100);
await Bauen.closeSheet('file');assert.equal(Bauen.state.file.id,'file2');assert.equal(Bauen.state.files.length,2);assert.doesNotMatch(elements.get('sheetTabs').innerHTML,/Test.pdf/);
await Bauen.openSheet('file');assert.equal(Bauen.state.page,1);
await Bauen.togglePresentation();assert.ok(body.classList.contains('presentation-mode'));await Bauen.togglePresentation();assert.ok(!body.classList.contains('presentation-mode'));
elements.get('markerSize').value='12';elements.get('markerSize').onchange();
Bauen.setReviewCollapsed(true);assert.ok(body.classList.contains('review-collapsed'));Bauen.setReviewCollapsed(false);assert.ok(!body.classList.contains('review-collapsed'));
console.log('PASS workspace: tabs, page and zoom restoration, closing without deleting, presentation fallback and panel collapse.');
// Quality tools render the real module against an isolated API fixture.
assert.ok(elements.get('qualityBtn'));
const qualityInfo={registered_reference_pages:0,ground_truths:[],runs:[],files:[{id:'file',name:'Test.pdf',sha256:'a'.repeat(64),pages:[{index:0,name:'Page 1'}]}],counts:[],note:'Fixture only'};
globalThis.fetch=async url=>({ok:true,json:async()=>{assert.ok(url.endsWith('/quality'));return qualityInfo;}});
await Bauen.openQuality();assert.equal(elements.get('dialogTitle').textContent,'Precisão do motor');
assert.ok(elements.get('dialogContent').innerHTML.includes('Nenhum gabarito foi registrado'));
await elements.get('qualityFreeze').click();
assert.equal(elements.get('dialogTitle').textContent,'Guardar gabarito conferido');
assert.ok(elements.get('qualityComplete'));assert.ok(elements.get('qualityReviewer'));
elements.get('dialog').close();
// A pending task closes its dialog and leaves shared foreground state available.
let releasePoll,submitted=0;
globalThis.fetch=async(url,options)=>{
 if(url==='/api/v1/tasks'){submitted++;return {ok:true,json:async()=>({id:'unit-task',status:'queued',progress:0,stage:'Na fila'})};}
 if(url==='/api/v1/tasks/unit-task')return await new Promise(resolve=>releasePoll=()=>resolve({ok:true,json:async()=>({id:'unit-task',status:'completed',progress:100,stage:'Concluído',result:{found:3}})}));
 throw Error('Unexpected request '+url);
};
elements.get('dialog').showModal();
const pending=Bauen.taskRequest('/files/file/auto-count-pdf',{page:0},'Unit task');
for(let i=0;i<4;i++)await new Promise(r=>setImmediate(r));
assert.equal(elements.get('dialog').open,false);assert.equal(Bauen.state.busy,false);
assert.equal(elements.get('taskPanel').hidden,false);
await assert.rejects(()=>Bauen.taskRequest('/files/file/auto-count-pdf',{}),/Já há uma análise/);
assert.equal(submitted,1);releasePoll();assert.deepEqual(await pending,{found:3});
assert.equal(elements.get('taskProgress').value,100);
console.log('PASS modules: startup, PDF, manual handler, nonblocking task, duplicate-submit guard, completion.');
// Toast timer belongs to the DOM double, not a real user session.
process.exit(0);
