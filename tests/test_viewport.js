// Node-only tests for stale detail requests and viewport memory lifecycle.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const source=fs.readFileSync(require('node:path').join(__dirname,'../bauen/static/modules/viewer.js'),'utf8');
const attrs={},revoked=[],timers=[],messages=[];
const layer={setAttribute:(k,v)=>attrs[k]=v,removeAttribute:k=>delete attrs[k]};
const state={file:{id:'one',kind:'pdf',status:'ready',metadata:{pages:[{width:3370,height:2384}]}},page:0,baseW:1000,baseH:707,view:{x:120,y:300,w:100,h:70}};
let resolveFetch,fetches=0;
const context=vm.createContext({state,console,URLSearchParams,Math,Number,Image:class {async decode(){}},
  window:{devicePixelRatio:1},URL:{createObjectURL:()=>`blob:${fetches}`,revokeObjectURL:u=>revoked.push(u)},
  $:id=>id==='drawingDetail'?layer:{getScreenCTM:()=>({a:10})},toast:m=>messages.push(m),
  setTimeout:(f,t)=>{timers.push(f);return timers.length;},clearTimeout:()=>{},
  fetch:async()=>{fetches++;await new Promise(r=>resolveFetch=r);return {ok:true,headers:{get:()=>'.12,.4,.1,.1'},blob:async()=>({})};}});
vm.runInContext('let detailTimer,detailEpoch=0,detailBusy=false,detailUrl=null;'+source.slice(source.indexOf('function clearDetail(){'),source.lastIndexOf('\n}')),context);
(async()=>{
  const pending=vm.runInContext('refreshDetail()',context);
  vm.runInContext('clearDetail()',context);resolveFetch();await pending;
  assert.equal(attrs.visibility,'hidden');assert.equal(attrs.href,undefined);
  const valid=vm.runInContext('refreshDetail()',context);resolveFetch();await valid;
  assert.equal(attrs.visibility,'visible');assert.equal(attrs.x,120);assert.equal(attrs.width,100);
  assert.equal(attrs.href,'blob:2');
  vm.runInContext('clearDetail()',context);assert.deepEqual(revoked,['blob:2']);
  const once=vm.runInContext('refreshDetail()',context);
  await vm.runInContext('refreshDetail()',context);assert.equal(fetches,3);assert.ok(timers.length);
  resolveFetch();await once;
  state.file.kind='dxf';await vm.runInContext('refreshDetail()',context);assert.equal(fetches,3);
  assert.equal(messages.length,0);console.log('Viewport: stale responses, alignment, URL cleanup, single request and DXF fallback passed.');
})().catch(e=>{console.error(e);process.exitCode=1;});
