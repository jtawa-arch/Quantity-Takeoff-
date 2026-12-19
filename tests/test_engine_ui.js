// Exercise the shipped UI + real server + layered search against independent placements.
const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),net=require('node:net');
const {spawn,spawnSync}=require('node:child_process'),assert=require('node:assert/strict');
const {chromium}=require('playwright'),root=path.resolve(__dirname,'..');
const python=process.env.BAUEN_PYTHON||'python',tmp=fs.mkdtempSync(path.join(os.tmpdir(),'bauen-engine-'));
let server,browser;
async function main(){
 const fixture=path.join(tmp,'symbols.pdf');
 const result=spawnSync(python,['-c','from pathlib import Path; from benchmarks.fixtures import fixture; import sys; fixture(Path(sys.argv[1]))',fixture],{cwd:root,encoding:'utf8'});
 assert.equal(result.status,0,result.stderr);
 const socket=net.createServer();await new Promise(r=>socket.listen(0,'127.0.0.1',r));const port=socket.address().port;await new Promise(r=>socket.close(r));
 server=spawn(python,['-u','run.py','--no-browser','--port',String(port),'--data-dir',path.join(tmp,'data')],{cwd:root,stdio:['ignore','pipe','pipe'],env:{...process.env,QTO_COFRE:'memoria'}});
 let logs='';server.stdout.on('data',d=>logs+=d);server.stderr.on('data',d=>logs+=d);
 const url='http://127.0.0.1:'+port;
 for(let i=0;i<100;i++){
  try{if((await fetch(url+'/api/v1/health')).ok)break;}catch{}
  if(server.exitCode!==null)throw Error(logs);
  await new Promise(r=>setTimeout(r,100));
 }
 browser=await chromium.launch({headless:true,...(process.env.CHROMIUM_EXECUTABLE?{executablePath:process.env.CHROMIUM_EXECUTABLE,args:['--no-sandbox','--disable-dev-shm-usage','--no-zygote','--disable-gpu']}: {})});
 const p=await browser.newPage({viewport:{width:1440,height:1000}}),errors=[],outcomes=new Map();await require('./browser_support')(p);
 p.on('pageerror',e=>errors.push(e.message));
 p.on('response',async r=>{if(r.status()>=400)errors.push(r.status()+': '+r.url());if(/\/tasks\/[^/]+$/.test(r.url())){const job=await r.json();if(job.status==='completed')outcomes.set(job.id,job.result);}});
 await p.goto(url);await p.waitForFunction(()=>state.catalog.length>0);
 await p.locator('#emptyImport').click();await p.locator('#projectName').fill('Busca em camadas');await p.locator('#dialogSubmit').click();
 await p.waitForFunction(()=>state.project&&!state.busy&&!$('dialog').open);
 await require('./browser_support').importPlant(p,fixture);await p.waitForFunction(()=>state.file?.status==='ready'&&!state.busy);
 // Rectangle in page points, drawn with the mouse.
 async function drag(x0,y0,x1,y1){
  const [a,b]=await p.evaluate(corners=>{
   const svg=$('plan'),m=svg.getScreenCTM();
   return corners.map(([x,y])=>{const q=svg.createSVGPoint();q.x=x/360*state.baseW;q.y=y/250*state.baseH;const v=q.matrixTransform(m);return {x:v.x,y:v.y};});
  },[[x0,y0],[x1,y1]]);
  await p.mouse.move(a.x,a.y);await p.mouse.down();await p.mouse.move(b.x,b.y,{steps:8});await p.mouse.up();
 }
 async function search(category,area='page'){
  await p.locator('#toolsMenuBtn').click();await p.locator('#autoBtn').click();await p.locator('#autoCategory').selectOption(category);await p.locator('#autoArea').selectOption(area);await p.locator('#dialogSubmit').click();
  await p.waitForFunction(()=>state.mode==='template'&&!state.busy);await drag(35,40,55,60);
 }
 const ended=()=>p.waitForFunction(()=>$('taskTitle').textContent==='Busca concluída'&&!$('taskPanel').hidden&&!state.busy);
 await search('SDAI-001');await ended();
 const [outcome]=outcomes.values(),{diagnostics}=outcome;
 assert.equal(outcomes.size,1);assert.deepEqual([outcome.found,outcome.pending,outcome.method],[8,8,'assinatura vetorial']);
 assert.deepEqual([diagnostics.engine,diagnostics.layer,diagnostics.raster_search],['camadas-v1','vector',undefined]);
 const saved=await p.evaluate(()=>state.marks.map(m=>({x:m.x,y:m.y,status:m.status,attrs:m.attrs})));
 assert.equal(saved.length,8);assert.ok(saved.every(m=>m.status==='pending'&&m.attrs.engine==='signature-v1'&&m.attrs.score>=.86&&m.attrs.score<=1));
 assert.ok(saved.some(m=>Math.abs(m.attrs.angle-37)<.5));assert.ok(saved.some(m=>Math.abs(m.attrs.scale-1.18)<.03));
 // The mirrored symbol and the one with an extra line are different devices.
 for(const [x,y] of [[250,130],[310,130]])assert.ok(saved.every(m=>Math.hypot(m.x*360-x,m.y*250-y)>5));
 // Provisional results leave the drawing as soon as the final ones arrive.
 assert.equal(await p.locator('#foundMarkers circle').count(),0);assert.equal(await p.locator('#markers g').count(),8);
 assert.match(await p.locator('#taskStage').textContent(),/^8 símbolos novos em [\d,]+ s, por assinatura vetorial\. Entram como pendentes\.$/);
 await p.locator('#taskResult').click();
 assert.equal(await p.locator('#taskPanel').isVisible(),false);assert.equal(await p.locator('#statusFilter').inputValue(),'pending');
 assert.equal(await p.locator('#rows [data-check]').count(),8);assert.match(await p.locator('#rows').textContent(),/\d+% de semelhança/);
 // Confirm everything above the threshold. The threshold is saved with the project; Ctrl+Z undoes it.
 assert.equal(await p.locator('#confidence').inputValue(),'90');
 const floor=Math.min(...saved.map(m=>Math.floor(m.attrs.score*100+1e-6)));
 await p.locator('#confidence').fill('100');
 const exact=saved.filter(m=>m.attrs.score>=1-1e-8).length;
 assert.equal(await p.locator('#confirmAbove').textContent(),`Confirmar ${exact}`);assert.equal(await p.locator('#confirmAbove').isDisabled(),!exact);
 await p.locator('#confidence').fill(String(floor));await p.locator('#confidence').blur();
 await p.waitForFunction(value=>state.projects.find(x=>x.id===state.project).settings.threshold===value,floor/100);
 assert.equal(await p.locator('#confirmAbove').textContent(),'Confirmar 8');
 await p.locator('#confirmAbove').click();assert.match(await p.locator('#dialogContent').textContent(),/8 ocorrências pendentes/);
 await p.locator('#dialogSubmit').click();await p.waitForFunction(()=>$('confirmedCount').textContent==='8'&&!$('dialog').open);
 assert.equal(await p.locator('#pendingCount').textContent(),'0');assert.equal(await p.locator('#confidenceBar').isVisible(),false);
 await p.evaluate(()=>document.activeElement.blur());await p.keyboard.press('Control+z');
 await p.waitForFunction(()=>$('pendingCount').textContent==='8'&&$('confirmedCount').textContent==='0');
 // A region limits the search: the second rectangle holds only the two symbols on its left half.
 await search('SDAI-002','draw');
 await p.waitForFunction(()=>/arraste a região/.test($('viewerCaption').textContent));assert.equal(outcomes.size,1);
 await drag(20,100,130,160);await ended();
 const second=await p.evaluate(()=>state.marks.filter(m=>m.category_id==='SDAI-002').map(m=>[Math.round(m.x*360),Math.round(m.y*250)]));
 assert.deepEqual(second.sort(([a],[b])=>a-b),[[45,130],[105,130]]);assert.match(await p.locator('#taskStage').textContent(),/^2 símbolos novos/);
 await p.locator('#taskDismiss').click();assert.equal(await p.locator('#taskPanel').isVisible(),false);
 await p.reload();await p.waitForFunction(()=>state.marks.length===10&&!state.busy);
 assert.equal(await p.locator('#confidence').inputValue(),String(floor));
 const exp=await p.evaluate(async()=>{
  const r=await fetch(`/api/v1/projects/${state.project}/export.json`);return {status:r.status,data:await r.json()};
 });
 assert.equal(exp.status,200);assert.equal(exp.data.application_version,(await (await fetch(url+'/api/v1/health')).json()).version);
 assert.equal(exp.data.occurrences.length,10);assert.ok(exp.data.occurrences.every(m=>m.attrs.engine==='signature-v1'));
 assert.deepEqual(errors,[]);
 console.log('PASS search UI: 8 pending with score, distractors excluded, threshold confirmed and undone, drawn region, settings and geometry persisted and exported.');
}
main().catch(e=>{console.error(e);process.exitCode=1;}).finally(async()=>{if(browser)await browser.close();if(server)server.kill();fs.rmSync(tmp,{recursive:true,force:true});});
