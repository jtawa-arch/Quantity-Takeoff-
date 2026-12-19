// End-to-end v0.11 against real Flask/Waitress instances and temporary databases.
// BAUEN_PYTHON points to an environment with requirements.txt installed.
const fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const {spawn,spawnSync}=require('node:child_process'),net=require('node:net');
const assert=require('node:assert/strict'),{chromium}=require('playwright');
const root=path.resolve(__dirname,'..'),tmp=fs.mkdtempSync(path.join(os.tmpdir(),'bauen-ui-'));
const python=process.env.BAUEN_PYTHON||'python',servers=[];
const fixtures=spawnSync(python,['-c',`
from pathlib import Path
import sys,fitz,ezdxf
p=Path(sys.argv[1]);d=fitz.open();s=d.new_page(width=420,height=300)
for x in (40,160,280):
 s.draw_circle((x+9,59),9,color=(1,0,0),width=3)
 s.draw_line((x+9,68),(x+9,78),color=(1,0,0),width=3)
d.save(p/'drawing.pdf');d.close()
d=ezdxf.new();d.layers.new('HIDDEN',dxfattribs={'color':-1})
b=d.blocks.new('DETECTOR');b.add_circle((0,0),3)
d.modelspace().add_lwpolyline([(0,0),(400,0),(400,300),(0,300)],close=True)
for x in (80,200):d.modelspace().add_blockref('DETECTOR',(x,150))
d.modelspace().add_blockref('DETECTOR',(300,250),dxfattribs={'layer':'HIDDEN'})
d.saveas(p/'drawing.dxf')
`,tmp],{encoding:'utf8'});
assert.equal(fixtures.status,0,fixtures.stderr);
async function start(name){
 const server=net.createServer();await new Promise(r=>server.listen(0,'127.0.0.1',r));
 const port=server.address().port;await new Promise(r=>server.close(r));
 const child=spawn(python,['-u','run.py','--no-browser','--port',String(port),'--data-dir',path.join(tmp,name)],{cwd:root,stdio:['ignore','pipe','pipe'],env:{...process.env,QTO_COFRE:'memoria'}});
 servers.push(child);let logs='';child.stdout.on('data',d=>logs+=d);child.stderr.on('data',d=>logs+=d);
 const url='http://127.0.0.1:'+port;
 for(let i=0;i<100;i++){
  try{if((await fetch(url+'/api/v1/health')).ok)return url;}catch{}
  if(child.exitCode!==null)throw Error(logs);
  await new Promise(r=>setTimeout(r,100));
 }
 throw Error('Server did not start: '+logs);
}
async function main(){
 const url=await start('data'),restoredUrl=await start('restored');
 const browser=await chromium.launch({headless:true,...(process.env.CHROMIUM_EXECUTABLE?{executablePath:process.env.CHROMIUM_EXECUTABLE,args:['--no-sandbox','--disable-dev-shm-usage','--no-zygote','--disable-gpu']}: {})});
 try{
  const p=await browser.newPage({viewport:{width:1440,height:1000},acceptDownloads:true}),errors=[];await require('./browser_support')(p);
  p.on('pageerror',e=>errors.push(e.message));
  p.on('response',r=>{if(r.status()>=400)errors.push(r.status()+': '+r.url());});
  const idle=()=>p.waitForFunction(()=>!state.busy&&!$('dialog').open);
  async function quick(query){
   await p.locator('#commandsBtn').click();await p.locator('#commandSearch').fill(query);
   await p.locator('#commandResults button').first().click();await p.waitForFunction(()=>!state.busy&&$('dialog').open);
  }
  async function dragBox(x,y,w,h){
   const points=await p.evaluate(({x,y,w,h})=>{
    const svg=$('plan'),m=svg.getScreenCTM();
    const point=(a,b)=>{const q=svg.createSVGPoint();q.x=a*state.baseW;q.y=b*state.baseH;const v=q.matrixTransform(m);return {x:v.x,y:v.y};};
    return [point(x,y),point(x+w,y+h)];
   },{x,y,w,h});
   await p.mouse.move(points[0].x,points[0].y);await p.mouse.down();
   await p.mouse.move(points[1].x,points[1].y,{steps:8});await p.mouse.up();
  }
  await p.goto(url);await p.waitForFunction(()=>state.catalog.length>0);
  await p.locator('#emptyImport').click();await p.locator('#projectName').fill('Projeto UI');await p.locator('#dialogSubmit').click();await idle();
  await require('./browser_support').importPlant(p,path.join(tmp,'drawing.pdf'));await p.waitForFunction(()=>state.file?.status==='ready'&&!state.busy);
  await p.locator('#toolsMenuBtn').click();await p.locator('#autoBtn').click();await p.locator('#autoCategory').selectOption('SDAI-001');await p.locator('#dialogSubmit').click();await idle();
  await dragBox(38/420,48/300,24/420,32/300);await p.waitForFunction(()=>$('pendingCount').textContent==='3'&&!$('taskResult').hidden&&!state.busy);
  // Nothing enters the count by itself: the three findings are confirmed in the list.
  assert.equal(await p.locator('#confirmedCount').textContent(),'0');
  await p.locator('#taskResult').click();await p.locator('#confirmAbove').click();await p.locator('#dialogSubmit').click();
  await p.waitForFunction(()=>$('confirmedCount').textContent==='3'&&!$('dialog').open);
  await quick('Áreas excluídas');await p.locator('#addZone').click();
  await dragBox(270/420,44/300,42/420,42/300);
  await p.locator('#zoneName').fill('Legenda lateral');await p.locator('#dialogSubmit').click();
  await p.waitForFunction(()=>$('dialogTitle').textContent==='Conferir área excluída');
  assert.match(await p.locator('#dialogContent').textContent(),/1 ponto/);
  assert.equal(await p.locator('#confirmedCount').textContent(),'3');
  await p.locator('#dialogSubmit').click();await idle();
  assert.equal(await p.locator('#confirmedCount').textContent(),'2');assert.equal(await p.locator('#excludedAreas rect').count(),1);
  await p.reload();await p.waitForFunction(()=>state.marks.length===3&&!state.busy);
  assert.equal(await p.locator('#excludedAreas rect').count(),1);assert.equal(await p.locator('#confirmedCount').textContent(),'2');

  await quick('Gerenciar plantas');await p.locator('[data-rename-file]').click();
  await p.locator('#managedName').fill('Planta revisada.pdf');await p.locator('#dialogSubmit').click();await idle();
  assert.equal(await p.locator('#fileTitle').textContent(),'Planta revisada.pdf');
  await quick('Gerenciar plantas');await p.locator('[data-remove-file]').click();await p.locator('#dialogSubmit').click();await idle();
  assert.equal(await p.locator('#confirmedCount').textContent(),'0');
  await quick('Gerenciar plantas');await p.locator('[data-restore-file]').click();await p.waitForFunction(()=>!state.busy&&state.file);
  await p.locator('#cancelDialog').click();assert.equal(await p.locator('#confirmedCount').textContent(),'2');

  await quick('Gerenciar projetos');await p.locator('#manageProjects').click();await p.locator('#renameProject').click();
  await p.locator('#managedName').fill('Projeto renomeado');await p.locator('#dialogSubmit').click();await idle();
  assert.equal(await p.locator('#projectTitle').textContent(),'Projeto renomeado');
  await quick('Gerenciar projetos');await p.locator('#manageProjects').click();await p.locator('#archiveProject').click();await p.locator('#dialogSubmit').click();await idle();
  assert.equal(await p.locator('#confirmedCount').textContent(),'0');
  await quick('Gerenciar projetos');await p.locator('[data-restore-project]').click();await p.waitForFunction(()=>!state.busy&&state.project);
  await p.locator('#cancelDialog').click();assert.equal(await p.locator('#confirmedCount').textContent(),'2');

  // Projeto em arquivo .qto: exportar, conferir e importar como cópia, sem mexer no original.
  await quick('Gerenciar projetos');await p.locator('#manageProjects').click();
  const [qto]=await Promise.all([p.waitForEvent('download'),p.locator('#exportProject').click()]);
  assert.match(qto.suggestedFilename(),/^Projeto renomeado \d{4}-\d{2}-\d{2}\.qto$/);
  const qtoPath=path.join(tmp,'compartilhado.qto');await qto.saveAs(qtoPath);
  await p.locator('summary',{hasText:'Importar projeto'}).click();
  await p.locator('#qtoSource').fill(`"${qtoPath}"`);await p.locator('#previewProjectImport').click();
  await p.waitForFunction(()=>$('dialogTitle').textContent==='Importar projeto'&&!state.busy);
  assert.match(await p.locator('#dialogContent').textContent(),/1 planta · 3 ocorrências \(2 confirmadas\).*já existe neste computador/s);
  assert.equal(await p.locator('input[name="qtoMode"]:checked').getAttribute('value'),'copia');
  await p.locator('#dialogSubmit').click();await p.waitForFunction(()=>state.projects.length===2&&!state.busy&&!$('dialog').open);
  assert.equal(await p.locator('#projectTitle').textContent(),'Projeto renomeado (cópia)');
  assert.equal(await p.locator('#confirmedCount').textContent(),'2');
  const original=await p.evaluate(()=>state.projects.find(x=>x.name==='Projeto renomeado').id);
  await p.locator('#projectSelect').selectOption(original);await p.waitForFunction(id=>state.project===id&&!state.busy&&state.file,original);
  assert.equal(await p.locator('#confirmedCount').textContent(),'2');

  await quick('Validar textos');await p.locator('#symbolTextTask').selectOption('conferir');
  assert.equal(await p.locator('#textRuleList').textContent(),'Nenhuma etiqueta cadastrada.');
  await p.locator('#symbolTextPattern').fill('am');await p.locator('#symbolTextCategory').selectOption('SDAI-003');await p.locator('#textRuleSave').click();
  await p.waitForFunction(()=>$('textRuleList').querySelector('[data-toggle-rule="AM"]')?.textContent==='Desativar'&&!$('dialogSubmit').disabled);
  await p.locator('[data-toggle-rule="AM"]').click();
  await p.waitForFunction(()=>$('textRuleList').querySelector('[data-toggle-rule="AM"]').textContent==='Ativar'&&!$('dialogSubmit').disabled);
  await p.locator('#cancelDialog').click();
  await quick('Dados e backup');await p.locator('#createBackup').click();
  await p.locator('#backupOutcome a').waitFor();
  const [download]=await Promise.all([p.waitForEvent('download'),p.locator('#backupOutcome a').click()]);
  const backup=path.join(tmp,'saved-backup.zip');await download.saveAs(backup);assert.ok(fs.statSync(backup).size>1000);
  await p.locator('#cancelDialog').click();

  await p.locator('#railProject').click();await p.locator('#category').selectOption('SDAI-001');await p.locator('#railProject').click();
  await require('./browser_support').importPlant(p,path.join(tmp,'drawing.dxf'));await p.waitForFunction(()=>state.file?.kind==='dxf'&&!state.busy);
  await p.locator('#toolsMenuBtn').click();await p.locator('#autoBtn').click();
  for(const checkbox of await p.locator('[data-cad-source]').all())await checkbox.check();
  await p.locator('#dialogSubmit').click();
  await p.waitForFunction(()=>$('dialogTitle').textContent==='Conferir contagem CAD');
  assert.match(await p.locator('.preview-counts').textContent(),/2 ocorrência/);
  assert.equal(await p.locator('#confirmedCount').textContent(),'2');
  await p.locator('#inspectCad').click();assert.equal(await p.locator('#cadReviewBar').isVisible(),true);
  await p.locator('#cadReturnPreview').click();await p.locator('#dialogSubmit').click();await idle();
  assert.equal(await p.locator('#confirmedCount').textContent(),'2');assert.equal(await p.locator('#pendingCount').textContent(),'3');
  assert.equal(await p.evaluate(()=>state.marks.filter(m=>m.category_id==='SDAI-001'&&m.status==='pending'&&m.attrs.score===1).length),2);
  assert.equal(await p.locator('#cadReviewBar').isVisible(),false);

  const restored=await browser.newPage({viewport:{width:1100,height:900}});await require('./browser_support')(restored);restored.on('pageerror',e=>errors.push(e.message));
  restored.on('response',r=>{if(r.status()>=400)errors.push(r.status()+': '+r.url());});
  await restored.goto(restoredUrl);await restored.waitForFunction(()=>state.catalog.length>0);
  await restored.locator('#viewMenuBtn').click();await restored.locator('#dataSettingsBtn').click();
  await restored.locator('.data-import summary').click();await restored.locator('#importSource').fill(backup);
  await restored.locator('#previewDataImport').click();await restored.waitForFunction(()=>$('dialogTitle').textContent==='Conferir importação de dados'&&!state.busy);
  await restored.locator('#dialogSubmit').click();await restored.waitForFunction(()=>state.project&&state.file&&!state.busy);
  assert.equal(await restored.locator('#projectTitle').textContent(),'Projeto renomeado');
  assert.equal(await restored.locator('#confirmedCount').textContent(),'2');assert.equal(await restored.locator('#excludedAreas rect').count(),1);

  // New dialogs also fit a narrow screen with enlarged text.
  await p.setViewportSize({width:375,height:900});
  await p.evaluate(()=>document.body.classList.add('large-type'));
  for(const query of ['Gerenciar plantas','Gerenciar projetos','Dados e backup']){
   await quick(query);
   assert.equal(await p.locator('#dialogContent').evaluate(e=>e.scrollWidth<=e.clientWidth+1),true,query);
   await p.locator('#cancelDialog').click();
  }
  assert.deepEqual(errors,[]);
  console.log('PASS: real PDF recognition, drawn exclusion preview and persistence, rename/remove/restore file, rename/archive/restore project, project .qto export and import as a copy, complete backup download and restore, CAD preview/inspection/pending results, narrow dialogs; no browser/HTTP errors.');
 }finally{await browser.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1;}).finally(()=>{
 for(const child of servers)child.kill('SIGTERM');
 // Processes close database files before the OS removes the temporary tree.
 Promise.all(servers.map(c=>new Promise(r=>c.exitCode!==null?r():c.once('exit',r)))).then(()=>fs.rmSync(tmp,{recursive:true,force:true}));
});
