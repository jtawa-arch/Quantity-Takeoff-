// Exercise the shipped UI + real server + geometry engine against independent placements.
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
 server=spawn(python,['-u','run.py','--no-browser','--port',String(port),'--data-dir',path.join(tmp,'data')],{cwd:root,stdio:['ignore','pipe','pipe']});
 let logs='';server.stdout.on('data',d=>logs+=d);server.stderr.on('data',d=>logs+=d);
 const url='http://127.0.0.1:'+port;
 for(let i=0;i<100;i++){
  try{if((await fetch(url+'/api/v1/health')).ok)break;}catch{}
  if(server.exitCode!==null)throw Error(logs);
  await new Promise(r=>setTimeout(r,100));
 }
 browser=await chromium.launch({headless:true,...(process.env.CHROMIUM_EXECUTABLE?{executablePath:process.env.CHROMIUM_EXECUTABLE,args:['--no-sandbox','--disable-dev-shm-usage','--no-zygote','--disable-gpu']}: {})});
 const p=await browser.newPage({viewport:{width:1440,height:1000}}),errors=[],outcomes=[];await require('./browser_support')(p);
 p.on('pageerror',e=>errors.push(e.message));
 p.on('response',async r=>{if(r.status()>=400)errors.push(r.status()+': '+r.url());if(r.url().endsWith('/auto-count-pdf'))outcomes.push(await r.json());if(/\/tasks\/[^/]+$/.test(r.url())){const job=await r.json();if(job.status==='completed'&&job.result?.method&&!outcomes.some(r=>r===job.result))outcomes.push(job.result);}});
 await p.goto(url);await p.waitForFunction(()=>state.catalog.length>0);
 await p.locator('#emptyImport').click();await p.locator('#projectName').fill('Motor v0.12');await p.locator('#dialogSubmit').click();
 await p.waitForFunction(()=>state.project&&!state.busy&&!$('dialog').open);
 await p.locator('#fileInput').setInputFiles(fixture);await p.waitForFunction(()=>state.file?.status==='ready'&&!state.busy);
 await p.locator('#autoBtn').click();await p.locator('#autoCategory').selectOption('SDAI-001');await p.locator('#dialogSubmit').click();
 await p.waitForFunction(()=>state.mode==='template'&&!state.busy);
 const points=await p.evaluate(()=>{
  const svg=$('plan'),m=svg.getScreenCTM();
  return [[35/360,40/250],[55/360,60/250]].map(([x,y])=>{const q=svg.createSVGPoint();q.x=x*state.baseW;q.y=y*state.baseH;const v=q.matrixTransform(m);return {x:v.x,y:v.y};});
 });
 await p.mouse.move(points[0].x,points[0].y);await p.mouse.down();await p.mouse.move(points[1].x,points[1].y,{steps:8});await p.mouse.up();
 await p.waitForFunction(()=>state.marks.length===8&&!state.busy);
 assert.equal(outcomes.length,1);assert.equal(outcomes[0].diagnostics.engine_version,'geometry-v2');
 assert.equal(outcomes[0].diagnostics.raster_context_suppressed,1);
 const saved=await p.evaluate(()=>state.marks.map(m=>({x:m.x,y:m.y,status:m.status,attrs:m.attrs})));
 assert.equal(saved.filter(m=>m.status==='confirmed').length,2);assert.equal(saved.filter(m=>m.status==='pending').length,6);
 assert.ok(saved.every(m=>m.attrs.engine==='geometry-v2'));
 assert.ok(saved.some(m=>Math.abs(m.attrs.angle-37)<.3));
 assert.ok(saved.every(m=>Math.hypot(m.x*360-310,m.y*250-130)>5));
 await p.reload();await p.waitForFunction(()=>state.marks.length===8&&!state.busy);
 const exp=await p.evaluate(async()=>{
  const r=await fetch(`/api/v1/projects/${state.project}/export.json`);return {status:r.status,data:await r.json()};
 });
 assert.equal(exp.status,200);assert.equal(exp.data.application_version,(await (await fetch(url+'/api/v1/health')).json()).version);
 assert.equal(exp.data.occurrences.length,8);assert.ok(exp.data.occurrences.every(m=>m.attrs.engine==='geometry-v2'));
 assert.deepEqual(errors,[]);
 console.log('Engine UI passed: 8 detections, 2 confirmed / 6 pending, distractors excluded, geometry persisted and exported.');
}
main().catch(e=>{console.error(e);process.exitCode=1;}).finally(async()=>{if(browser)await browser.close();if(server)server.kill();fs.rmSync(tmp,{recursive:true,force:true});});
