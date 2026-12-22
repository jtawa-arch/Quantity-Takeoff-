// Plants by discipline folder and floor: the question at import, groups, menu, dragging, filter, matrix and export.
const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),net=require('node:net');
const {spawn,spawnSync}=require('node:child_process'),assert=require('node:assert/strict');
const {chromium}=require('playwright'),support=require('./browser_support'),root=path.resolve(__dirname,'..');
const python=process.env.BAUEN_PYTHON||'python',tmp=fs.mkdtempSync(path.join(os.tmpdir(),'bauen-floors-'));
let server,browser;
async function main(){
 const names=['SDAI-EX-1005-PV1-R00.pdf','SDAI-EX-1005-TER-R00.pdf','SDAI-EX-1005-SS1-R00.pdf','detalhes.pdf'];
 const made=spawnSync(python,['-c',`
import fitz,sys
for n,name in enumerate(sys.argv[1:]):
 with fitz.open() as d:
  p=d.new_page(width=400,height=300);p.draw_rect(fitz.Rect(40,40,120+n,90));d.save(name)
`,...names.map(name=>path.join(tmp,name))],{encoding:'utf8'});
 assert.equal(made.status,0,made.stderr);
 const socket=net.createServer();await new Promise(r=>socket.listen(0,'127.0.0.1',r));const port=socket.address().port;await new Promise(r=>socket.close(r));
 server=spawn(python,['-u','run.py','--no-browser','--port',String(port),'--data-dir',path.join(tmp,'data')],{cwd:root,stdio:['ignore','pipe','pipe'],env:{...process.env,QTO_COFRE:'memoria'}});
 let logs='';server.stdout.on('data',d=>logs+=d);server.stderr.on('data',d=>logs+=d);
 const url='http://127.0.0.1:'+port;
 for(let i=0;i<100;i++){try{if((await fetch(url+'/api/v1/health')).ok)break;}catch{}if(server.exitCode!==null)throw Error(logs);await new Promise(r=>setTimeout(r,100));}
 browser=await chromium.launch({headless:true,...(process.env.CHROMIUM_EXECUTABLE?{executablePath:process.env.CHROMIUM_EXECUTABLE,args:['--no-sandbox','--disable-dev-shm-usage','--no-zygote','--disable-gpu']}: {})});
 const p=await browser.newPage({viewport:{width:1440,height:1000},acceptDownloads:true}),errors=[];await support(p);
 p.on('pageerror',e=>errors.push(e.message));p.on('response',r=>{if(r.status()>=400&&!r.url().endsWith('/favicon.ico'))errors.push(r.status()+': '+r.url());});
 const text=id=>p.locator('#'+id).textContent(),idle=()=>p.waitForFunction(()=>!state.busy&&!$('dialog').open);
 const groups=()=>p.locator('#files .floor').evaluateAll(list=>list.map(g=>[g.querySelector('summary span').textContent,Number(g.querySelector('summary small').textContent),[...g.querySelectorAll('.plant')].map(row=>row.querySelector('.file-info').firstChild.textContent)]));
 const folders=()=>p.locator('#files .discipline').evaluateAll(list=>list.map(g=>[g.querySelector(':scope>summary span').textContent,Number(g.querySelector(':scope>summary small').textContent)]));
 const table=()=>p.locator('#summary tr').evaluateAll(list=>list.map(row=>[...row.children].map(cell=>cell.textContent)));
 const plant=name=>p.locator('#files .plant',{hasText:name}),moved=name=>p.waitForFunction(text=>$('toast').textContent===text,name);
 await p.goto(url);await p.waitForFunction(()=>state.catalog.length>0);
 await p.locator('#emptyImport').click();await p.locator('#projectName').fill('Edifício');await p.locator('#dialogSubmit').click();await p.waitForFunction(()=>state.project&&!state.busy&&!$('dialog').open);

 // A plant without a floor: the panel looks as it did, with no filter.
 await p.locator('#fileInput').setInputFiles(path.join(tmp,names[3]));await p.locator('#floorName').waitFor();
 assert.equal(await text('dialogTitle'),'Importar planta');assert.equal(await p.locator('#floorName').inputValue(),'');
 assert.match(await text('dialogContent'),/não indica o pavimento/);
 await p.keyboard.press('Escape');await p.waitForFunction(()=>!$('dialog').open);assert.equal(await p.evaluate(()=>state.files.length),0,'giving up imports nothing');
 await support.importPlant(p,path.join(tmp,names[3]));await p.waitForFunction(()=>state.files.length===1&&!state.busy);
 assert.equal(await p.locator('#floorBar').isVisible(),false);assert.equal(await text('floorScope'),'todas as plantas');

 // The floor is read from the file code; Enter accepts it.
 for(const [name,floor] of [[names[0],'Pavimento 1'],[names[1],'Térreo'],[names[2],'Subsolo 1']]){
  await p.locator('#fileInput').setInputFiles(path.join(tmp,name));await p.locator('#floorName').waitFor();
  assert.equal(await p.locator('#floorName').inputValue(),floor);await p.keyboard.press('Enter');
  await p.waitForFunction(name=>state.file?.name===name&&!state.busy,name);
 }
 assert.match(await text('fileKind'),/^PDF · 1 página · Subsolo 1$/);
 assert.equal(await p.locator('#floorBar').isVisible(),true);
 await p.evaluate(async()=>{
  const add=(file,category_id,status)=>api(`/files/${file.id}/marks`,{method:'POST',body:JSON.stringify({page:0,x:Math.random(),y:Math.random(),category_id,status})}),named=name=>state.files.find(f=>f.name.includes(name));
  for(const [name,category,status,times] of [['TER','SDAI-001','confirmed',3],['TER','SDAI-003','pending',1],['PV1','SDAI-001','confirmed',2],['PV1','SDAI-001','pending',1],['detalhes','SDAI-005','confirmed',1]])
   for(let i=0;i<times;i++)await add(named(name),category,status);
  await renderSummary();
 });
 await p.evaluate(()=>setSidebarCollapsed(false));
 const order=[['Subsolo 1',1,[names[2]]],['Térreo',1,[names[1]]],['Pavimento 1',1,[names[0]]],['Sem pavimento',1,[names[3]]]];
 assert.deepEqual(await groups(),order);
 // The plants of one discipline share a folder; with no code in the name, the only discipline in use.
 assert.deepEqual(await folders(),[['SDAI',4]]);

 // Groups fold, stay folded when the list is drawn again, and open for the plant that is opened.
 await p.locator('#files .floor[data-floor="Térreo"] summary').click();assert.equal(await plant(names[1]).isVisible(),false);
 await p.evaluate(()=>renderFiles());assert.equal(await plant(names[1]).isVisible(),false);
 await p.evaluate(()=>Bauen.openSheet(state.files.find(f=>f.pavimento==='Térreo').id));await idle();assert.equal(await plant(names[1]).isVisible(),true);

 // The menu belongs to the plant of the button, even when another menu was open.
 await plant(names[3]).locator('[popovertarget]').click();await plant(names[2]).locator('[popovertarget]').click();
 const menu=p.locator('#floorMenu');assert.equal(await menu.isVisible(),true);
 assert.deepEqual(await menu.locator('button').allTextContents(),['Subsolo 1','Térreo','Pavimento 1','Sem pavimento','Outro pavimento…','SDAI','Sem disciplina']);
 assert.deepEqual(await menu.locator('[aria-pressed=true]').allTextContents(),['Subsolo 1','SDAI']);
  await p.keyboard.press('ArrowDown');assert.equal(await p.evaluate(()=>document.activeElement.textContent),'Subsolo 1');
 await p.keyboard.press('Escape');assert.equal(await menu.isVisible(),false);
 assert.equal(await plant(names[2]).locator('[popovertarget]').evaluate(button=>button===document.activeElement),true);
 await plant(names[3]).locator('[popovertarget]').click();await menu.locator('[data-floor="Térreo"]').click();await moved('detalhes.pdf: Térreo.');
 // Within a floor, plants keep the order in which they were imported.
 assert.deepEqual((await groups())[1],['Térreo',2,[names[3],names[1]]]);assert.equal((await groups()).length,3);
 // Dragging does the same, and a drop on the group where the plant already is changes nothing.
 await plant(names[3]).dragTo(p.locator('#files .floor[data-floor="Pavimento 1"]'));await moved('detalhes.pdf: Pavimento 1.');
 assert.deepEqual((await groups()).map(([name,count])=>[name,count]),[['Subsolo 1',1],['Térreo',1],['Pavimento 1',2]]);
 const versions=()=>p.evaluate(()=>state.files.map(f=>f.version).join());
 const before=await versions();await plant(names[1]).dragTo(p.locator('#files .floor[data-floor="Térreo"]'));await p.waitForTimeout(200);assert.equal(await versions(),before);
 // A floor of the project's own, placed after another one.
 await plant(names[3]).locator('[popovertarget]').click();await p.locator('#floorOtherBtn').click();
 await p.locator('#floorName').selectOption('*');await p.locator('#dialogSubmit').click();assert.equal(await p.locator('#dialog').isVisible(),true,'a new floor needs a name');
 await p.locator('#floorNew').fill('Casa de bombas');await p.locator('#floorAfter').selectOption('Subsolo 1');await p.locator('#dialogSubmit').click();await moved('detalhes.pdf: Casa de bombas.');
 assert.deepEqual((await groups()).map(([name])=>name),['Subsolo 1','Casa de bombas','Térreo','Pavimento 1']);
 // Another folder from the menu; dragging onto a folder brings the plant back, on the same floor.
 await plant(names[3]).locator('[popovertarget]').click();await menu.locator('[data-discipline=""]').click();await moved('detalhes.pdf: pasta Sem disciplina.');
 assert.deepEqual(await folders(),[['SDAI',3],['Sem disciplina',1]]);
 assert.deepEqual(await p.locator('#files .discipline[data-discipline=""] .floor').evaluateAll(list=>list.map(g=>g.dataset.floor)),['Casa de bombas']);
 await plant(names[3]).dragTo(p.locator('#files .discipline[data-discipline="SDAI"]>summary'));await moved('detalhes.pdf: pasta SDAI.');
 assert.deepEqual(await folders(),[['SDAI',4]]);assert.deepEqual((await groups()).map(([name])=>name),['Subsolo 1','Casa de bombas','Térreo','Pavimento 1']);
 // A folder folds like a floor.
 await p.locator('#files .discipline>summary').click();assert.equal(await plant(names[1]).isVisible(),false);
 await p.evaluate(()=>renderFiles());assert.equal(await plant(names[1]).isVisible(),false);await p.locator('#files .discipline>summary').click();

 // Quantities: each floor with its subtotal, and the project total at the end.
 const all=[['SDAI','Conf.','Pend.'],['Subsolo 1','0','0'],['Nada contado neste pavimento.'],['Casa de bombas','1','0'],['Central de alarme','1','0'],['Térreo','3','1'],['Acionador manual','0','1'],['Detector de fumaça','3','0'],['Pavimento 1','2','1'],['Detector de fumaça','2','1'],['Total do projeto','6','2']];
 await p.waitForFunction(()=>$('summary').textContent.includes('Casa de bombas'));
 assert.deepEqual(await table(),all);assert.equal(await text('floorScope'),'todos os pavimentos');
 await p.locator('[data-fold="Térreo"]').click();assert.deepEqual(await table(),all.filter((_,i)=>i!==6&&i!==7));
 assert.equal(await p.locator('[data-fold="Térreo"]').getAttribute('aria-expanded'),'false');
 assert.equal(await p.evaluate(()=>document.activeElement.dataset.fold),'Térreo');await p.keyboard.press('Enter');assert.deepEqual(await table(),all);
 // Matrix: equipment in the rows, floors in the columns. It leaves the list as it was.
 await p.locator('#matrixBtn').click();
 assert.deepEqual(await table(),[['SDAI','Subsolo\u00a01','Casa de bombas','Térreo','Pavimento\u00a01','Total'],['Acionador manual','0','0','0+1','0','0+1'],['Central de alarme','0','1','0','0','1'],['Detector de fumaça','0','0','3','2+1','5+1'],['Total','0','1','3+1','2+1','6+2']]);
 assert.equal(await text('floorScope'),'todos os pavimentos · confirmados +pendentes');
 await p.locator('#matrixBtn').click();assert.deepEqual(await table(),all);
 // The filter limits the table, the subtitle and the export. The header keeps the whole project.
 await p.locator('#floorFilter').selectOption('Térreo');
 assert.deepEqual(await table(),[['SDAI','Conf.','Pend.'],['Acionador manual','0','1'],['Detector de fumaça','3','0'],['Total · Térreo','3','1']]);
 assert.equal(await text('floorScope'),'Térreo');assert.equal(await p.locator('#matrixBtn').isDisabled(),true);
 assert.deepEqual([await text('confirmedCount'),await text('pendingCount')],['6','2']);
 const download=async()=>{await p.locator('#exportMenuBtn').click();const note=await text('exportScope');const [file]=await Promise.all([p.waitForEvent('download'),p.locator('#jsonBtn').click()]);return [note,file.suggestedFilename(),JSON.parse(fs.readFileSync(await file.path(),'utf8'))];};
 const [note,name,only]=await download();assert.match(note,/só Térreo/);assert.equal(name,'BAUEN-quantitativos-terreo-v1.json');
 assert.equal(only.floor_filter,'Térreo');assert.deepEqual(only.files.map(f=>f.pavimento),['Térreo']);
 await p.locator('#floorFilter').selectOption('*');const [everything,,project]=await download();assert.match(everything,/todos os pavimentos/);
 assert.deepEqual(project.floors.map(f=>f.pavimento),['Subsolo 1','Casa de bombas','Térreo','Pavimento 1']);
 // A floor that repeats: the button beside the filter, only for a named floor.
 assert.equal(await p.locator('#repeatBtn').isDisabled(),true);
 await p.locator('#floorFilter').selectOption('Pavimento 1');assert.equal(await p.locator('#repeatBtn').isDisabled(),false);assert.equal(await text('repeatBtn'),'×1');
 await p.locator('#repeatBtn').click();await p.locator('#floorRepeat').waitFor();assert.equal(await text('dialogTitle'),'Repetições do pavimento');
 await p.locator('#floorRepeat').fill('3');await p.locator('#dialogSubmit').click();await p.waitForFunction(()=>!$('dialog').open&&$('repeatBtn').textContent==='×3');
 assert.match(await text('toast'),/^Pavimento 1: conta 3 vezes no total\.$/);
 // The floor as its plant has it, once, and the building below.
 assert.deepEqual(await table(),[['SDAI','Conf.','Pend.'],['Detector de fumaça','2','1'],['Um pavimento','2','1'],['Total · Pavimento 1 ×3','6','3']]);
 assert.equal(await text('floorScope'),'Pavimento 1 ×3');assert.deepEqual([await text('confirmedCount'),await text('pendingCount')],['10','4']);
 // All floors: the repeated one keeps its subtotal and closes with all its copies, also when folded.
 await p.locator('#floorFilter').selectOption('*');
 const repeated=[...all.slice(0,8),['Pavimento 1 ×3','2','1'],['Detector de fumaça','2','1'],['Total de 3 pavimentos','6','3'],['Total do projeto','10','4']];
 assert.deepEqual(await table(),repeated);
 await p.locator('[data-fold="Pavimento 1"]').click();assert.deepEqual(await table(),repeated.filter((_,i)=>i!==9));await p.locator('[data-fold="Pavimento 1"]').click();
 // Matrix: the column is one floor; the Total counts it three times.
 await p.locator('#matrixBtn').click();
 assert.deepEqual(await table(),[['SDAI','Subsolo\u00a01','Casa de bombas','Térreo','Pavimento\u00a01 ×3','Total'],['Acionador manual','0','0','0+1','0','0+1'],['Central de alarme','0','1','0','0','1'],['Detector de fumaça','0','0','3','2+1','9+3'],['Total','0','1','3+1','2+1','10+4']]);
 await p.locator('#matrixBtn').click();
 const [multiplied,,building]=await download();assert.match(multiplied,/Os repetidos saem multiplicados/);
 assert.deepEqual(building.floors.map(f=>f.repeticoes),[1,1,1,3]);assert.equal(building.items.find(i=>i.external_item_id==='SDAI-001').quantity,9);
 // Everything above was saved.
 await p.reload();await p.waitForFunction(()=>state.files.length===4&&!state.busy);assert.deepEqual((await groups()).map(([name,count])=>[name,count]),[['Subsolo 1',1],['Casa de bombas',1],['Térreo',1],['Pavimento 1',1]]);
 await p.waitForFunction(()=>$('summary').textContent.includes('Total de 3 pavimentos'));
 assert.deepEqual(errors,[]);
 console.log('PASS: floor suggestion at import, discipline folders, groups, menu, dragging, own floors, subtotals, matrix, filter, filtered export, repeated floor and reload.');
}
main().catch(e=>{console.error(e);process.exitCode=1;}).finally(async()=>{if(browser)await browser.close();if(server&&server.exitCode===null){server.kill();await new Promise(r=>server.once('exit',r));}fs.rmSync(tmp,{recursive:true,force:true});});
