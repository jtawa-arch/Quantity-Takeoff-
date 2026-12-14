// Real local OCR through UI, preview, inspect, apply, reload and export.
const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),net=require('node:net');
const {spawn,spawnSync}=require('node:child_process'),assert=require('node:assert/strict');
const {chromium}=require('playwright'),root=path.resolve(__dirname,'..');
const python=process.env.BAUEN_PYTHON||'python',tmp=fs.mkdtempSync(path.join(os.tmpdir(),'bauen-code-'));
let server,browser;
async function main(){
 let fixture=process.env.BAUEN_REAL_PDF;
 if(!fixture){fixture=path.join(tmp,'codes.pdf');const r=spawnSync(python,['-c',`
from pathlib import Path
import fitz,sys
with fitz.open() as d:
 p=d.new_page(width=600,height=400)
 for x,y,code in [(100,100,'TM1'),(250,150,'TM2'),(400,200,'TM3')]:
  p.draw_rect(fitz.Rect(x-5,y-5,x+5,y+5),color=(1,0,1),radius=.2)
  p.insert_text((x-7,y+17),code,fontsize=8,color=(1,0,1))
 d.save(sys.argv[1])
`,fixture],{cwd:root,encoding:'utf8'});assert.equal(r.status,0,r.stderr);}
 const socket=net.createServer();await new Promise(r=>socket.listen(0,'127.0.0.1',r));const port=socket.address().port;await new Promise(r=>socket.close(r));
 server=spawn(python,['-u','run.py','--no-browser','--port',String(port),'--data-dir',path.join(tmp,'data')],{cwd:root,stdio:['ignore','pipe','pipe']});
 let logs='';server.stdout.on('data',d=>logs+=d);server.stderr.on('data',d=>logs+=d);
 const url='http://127.0.0.1:'+port;
 for(let i=0;i<100;i++){try{if((await fetch(url+'/api/v1/health')).ok)break;}catch{}if(server.exitCode!==null)throw Error(logs);await new Promise(r=>setTimeout(r,100));}
 browser=await chromium.launch({headless:true,...(process.env.CHROMIUM_EXECUTABLE?{executablePath:process.env.CHROMIUM_EXECUTABLE,args:['--no-sandbox','--disable-dev-shm-usage','--no-zygote','--disable-gpu']}: {})});
 const p=await browser.newPage({viewport:{width:1440,height:1000}});await require('./browser_support')(p);p.setDefaultTimeout(180000);
 const errors=[];let preview;
 p.on('pageerror',e=>errors.push(e.message));p.on('response',async r=>{if(r.status()>=400)errors.push(r.status()+': '+r.url());if(r.url().endsWith('/symbol-text/preview'))preview=await r.json();if(/\/tasks\/[^/]+$/.test(r.url())){const j=await r.json();if(j.status==='completed'&&j.result?.by_code)preview=j.result;}});
 await p.goto(url);await p.waitForFunction(()=>state.catalog.length>0);
 await p.locator('#emptyImport').click();await p.locator('#projectName').fill('Símbolo + texto real');await p.locator('#dialogSubmit').click();await p.waitForFunction(()=>state.project&&!state.busy&&!$('dialog').open);
 await require('./browser_support').importPlant(p,fixture);await p.waitForFunction(()=>state.file?.status==='ready'&&!state.busy);
 // The label is associated with the chosen SDAI equipment in this project.
 await p.locator('#autoBtn').click();await p.locator('.advanced-settings summary').click();await p.locator('#autoSymbolText').click();
 await p.waitForFunction(()=>$('dialogTitle').textContent==='Buscar símbolo + texto'&&$('symbolTextPattern')&&!state.busy);
 assert.equal(await p.locator('#symbolTextPattern').inputValue(),'TM#');
 await p.locator('#symbolTextCategory').selectOption('SDAI-003');
 await p.locator('#dialogSubmit').click();await p.waitForFunction(()=>$('dialogTitle').textContent==='Conferir símbolos + texto'&&$('dialog').open,{},{timeout:180000});
 assert.equal(await p.evaluate(()=>state.marks.length),0);assert.ok(preview.labels.length>0);
 const codes=preview.by_code.map(r=>r.code);assert.ok(codes.includes('TM1')&&codes.includes('TM2'));
 if(process.env.BAUEN_REAL_PDF){assert.ok(preview.labels.length>=85);assert.ok(preview.by_code.find(r=>r.code==='TM2').positions>=15);}
 assert.ok(preview.counts.matched>0);
 await p.locator('#dialogContent details summary').click();await p.locator('[data-inspect-code]').first().click();
 assert.equal(await p.locator('#symbolTextPreview circle').count(),preview.labels.length);
 await p.locator('#returnSymbolText').click();await p.locator('#dialogSubmit').click();
 await p.waitForFunction(()=>state.marks.length>0&&!$('dialog').open);
 const rows=await p.evaluate(()=>state.marks);assert.ok(rows.every(r=>r.status==='pending'&&r.category_id==='SDAI-003'));
 assert.equal(rows.length,preview.labels.filter(r=>r.outcome!=='ambiguous').length);
 await p.reload();await p.waitForFunction(()=>state.marks.length>0&&!state.busy);
 const exported=await p.evaluate(async()=>await (await fetch(`/api/v1/projects/${state.project}/export.json`)).json());
 assert.equal(exported.application_version,(await (await fetch(url+'/api/v1/health')).json()).version);
 // RJ45 ports belong to telecom; an SDAI label counts positions only.
 assert.deepEqual(exported.telecom_by_code,[]);assert.ok(Object.values(exported.telecom_nomenclature).every(v=>v===0));
 assert.ok(exported.occurrences.some(r=>r.attrs.nomenclature_validation.code==='TM2'&&r.discipline==='SDAI'));
 assert.deepEqual((await p.evaluate(async()=>await (await fetch(`/api/v1/projects/${state.project}/nomenclature-rules`)).json())).map(r=>[r.pattern,r.category_id]),[['TM#','SDAI-003']]);
 if(process.env.BAUEN_REPORT){const report={...preview,exported};delete report.preview_token;fs.writeFileSync(process.env.BAUEN_REPORT,JSON.stringify(report,null,2));}
 assert.deepEqual(errors,[]);
 console.log('PASS symbol + text:',JSON.stringify({labels:preview.labels.length,counts:preview.counts,by_code:preview.by_code,stored:rows.length}));
}
main().catch(e=>{console.error(e);process.exitCode=1;}).finally(async()=>{if(browser)await browser.close();if(server)server.kill();fs.rmSync(tmp,{recursive:true,force:true});});
