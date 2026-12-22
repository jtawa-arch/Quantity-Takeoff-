// Plants by discipline folder and floor: the question at import, groups, menu, dragging, filter, matrix and export.
const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),net=require('node:net');
const {spawn,spawnSync}=require('node:child_process'),assert=require('node:assert/strict');
const {chromium}=require('playwright'),support=require('./browser_support'),root=path.resolve(__dirname,'..');
const python=process.env.BAUEN_PYTHON||'python',tmp=fs.mkdtempSync(path.join(os.tmpdir(),'bauen-floors-'));
let server,browser;
async function main(){
 const names=['SDAI-EX-1005-PV1-R00.pdf','SDAI-EX-1005-TER-R00.pdf','SDAI-EX-1005-SS1-R00.pdf','detalhes.pdf','SDAI-EX-1005-TIP1-R00.pdf'];
 const made=spawnSync(python,['-c',`
import fitz,sys
for n,name in enumerate(sys.argv[1:]):
 with fitz.open() as d:
  p=d.new_page(width=400,height=300);p.draw_rect(fitz.Rect(40,40,120+n,90))
  if 'TIP' in name:p.insert_text((40,250),'PLANTA DO PAVIMENTO TIPO 1',fontsize=10);p.insert_text((40,264),'(2\\u00ba AO 10\\u00ba PAVIMENTO)',fontsize=10)
  d.save(name)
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
 // Above the table, what a repeated floor is; without a range, where to say which floors it serves.
 const about=()=>p.locator('#summary .tipo-note p:not(.floor-chips)').textContent(),chips=()=>p.locator('#summary .floor-chips :is(span,button)').allTextContents();
 const pressed=()=>p.locator('#summary .floor-chips [aria-pressed=true]').allTextContents(),options=()=>p.locator('#floorFilter option').allTextContents();
 assert.equal(await about(),'Pavimento repetido: a mesma planta vale para 3 pavimentos. Cada quantidade abaixo é de um pavimento; o total conta 3 vezes. Para marcar os pavimentos, clique em ×3 e diga de qual a qual.');
 assert.deepEqual(await chips(),[]);
 // Without a range it is not known which floors it serves: nothing below it in the filter.
 assert.deepEqual(await options(),['Todos os pavimentos','Subsolo 1','Casa de bombas','Térreo','Pavimento 1 ×3']);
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
 // The title of a typical floor plant is read at the import; the user confirms or corrects it.
 await p.locator('#fileInput').setInputFiles(path.join(tmp,names[4]));await p.locator('#floorName').waitFor();
 assert.equal(await p.locator('#floorName').inputValue(),'Pavimento tipo 1');await p.keyboard.press('Enter');
 await p.waitForFunction(()=>!state.busy&&$('dialog').open&&$('dialogTitle').textContent==='Pavimento tipo na planta');
 assert.match(await text('tipoRead'),/^Lido no título da planta: “PLANTA DO PAVIMENTO TIPO 1 \(2º AO 10º PAVIMENTO\)”\. Confira/);
 const read=()=>p.evaluate(()=>['floorName','tipoFrom','tipoTo','floorRepeat'].filter(id=>$(id)).map(id=>$(id).value));
 assert.deepEqual(await read(),['Pavimento tipo 1','2','10','9']);
 // More times than the floors of the range does not go; the range fills in the times.
 await p.locator('#floorRepeat').fill('12');await p.locator('#dialogSubmit').click();assert.equal(await p.locator('#dialog').isVisible(),true);
 await p.locator('#tipoTo').fill('6');assert.equal(await p.locator('#floorRepeat').inputValue(),'5');
 await p.locator('#tipoTo').fill('10');assert.equal(await p.locator('#floorRepeat').inputValue(),'9');
 await p.locator('#dialogSubmit').click();await moved('Pavimento tipo 1: do 2º ao 10º, conta 9 vezes no total.');
 // In the building's sequence, at the place of its first floor. The filter lists the floors it serves, each
 // as a floor of the building; the range says how many they are, so no ×9.
 const storeys=Array.from({length:9},(_,i)=>`Pavimento ${i+2}`);
 assert.deepEqual((await groups()).map(([name])=>name),['Subsolo 1','Casa de bombas','Térreo','Pavimento 1','Pavimento tipo 1']);
 assert.deepEqual(await options(),['Todos os pavimentos','Subsolo 1','Casa de bombas','Térreo','Pavimento 1 ×3',...storeys]);
 // The plant list and the title of the open plant say which floors it serves.
 assert.equal(await p.locator('#files .floor[data-floor="Pavimento tipo 1"] .floor-repeat').textContent(),'2º ao 10º');
 assert.match(await text('fileKind'),/ · Pavimento tipo 1 · 2º ao 10º$/);
 await p.evaluate(async()=>{const file=state.files.find(f=>f.name.includes('TIP1'));for(const x of [.2,.4])await api(`/files/${file.id}/marks`,{method:'POST',body:JSON.stringify({page:0,x,y:.5,category_id:'SDAI-001',status:'confirmed'})});await renderSummary();});
 // One of its floors in the filter: what the plant has, once, as that floor alone. Above the table, the floors
 // it serves as buttons, that one pressed. The header keeps the building; the button beside the filter, ×1.
 await p.locator('#floorFilter').selectOption('Pavimento tipo 1|2');assert.equal(await text('floorScope'),'Pavimento 2 (Tipo 1)');
 assert.deepEqual(await chips(),storeys.map(name=>name.replace('Pavimento ','')+'º'));assert.deepEqual(await pressed(),['2º']);
 assert.equal(await about(),'Pavimento 2: a mesma planta do Pavimento tipo 1, que vale para os 9 pavimentos marcados. As quantidades abaixo são só deste pavimento.');
 assert.deepEqual(await table(),[['SDAI','Conf.','Pend.'],['Detector de fumaça','2','0'],['Total · Pavimento 2','2','0']]);
 assert.deepEqual([await text('confirmedCount'),await text('pendingCount')],['28','4']);assert.equal(await text('repeatBtn'),'×1');
 // Another, from the buttons above the table; the filter follows it.
 await p.locator('#summary [data-andar="5"]').click();
 assert.deepEqual(await pressed(),['5º']);assert.equal(await p.evaluate(()=>document.activeElement.dataset.andar),'5');
 assert.equal(await text('floorScope'),'Pavimento 5 (Tipo 1)');assert.equal(await p.locator('#floorFilter').inputValue(),'Pavimento tipo 1|5');
 assert.equal(await about(),'Pavimento 5: a mesma planta do Pavimento tipo 1, que vale para os 9 pavimentos marcados. As quantidades abaixo são só deste pavimento.');
 assert.deepEqual(await table(),[['SDAI','Conf.','Pend.'],['Detector de fumaça','2','0'],['Total · Pavimento 5','2','0']]);
 assert.deepEqual([await text('confirmedCount'),await text('pendingCount')],['28','4']);assert.equal(await text('repeatBtn'),'×1');
 // The export follows it.
 const [alone,aloneName,one]=await download();assert.match(alone,/só Pavimento 5 \(Tipo 1\),/);assert.equal(aloneName,'BAUEN-quantitativos-pavimento-5-tipo-1-v1.json');
 assert.equal(one.floor_number,5);assert.deepEqual(one.items.map(i=>[i.external_item_id,i.quantity]),[['SDAI-001',2]]);
 // Away to another floor and back, straight to the 8th.
 await p.locator('#floorFilter').selectOption('Térreo');assert.equal(await p.locator('#summary .tipo-note').count(),0);
 await p.locator('#floorFilter').selectOption('Pavimento tipo 1|8');assert.deepEqual(await pressed(),['8º']);assert.equal(await text('floorScope'),'Pavimento 8 (Tipo 1)');
 assert.equal(await p.locator('#repeatBtn').getAttribute('title'),'Pavimento 8 conta uma vez: é um dos pavimentos do Pavimento tipo 1, do 2º ao 10º. Clique para mudar o tipo ou ler na planta');
 // The button beside the filter, on one of its floors, changes the typical floor: only the even floors, five
 // of the nine. Which floors it serves is then not known: one option in the filter, the range above the table.
 await p.locator('#repeatBtn').click();await p.locator('#floorRepeat').waitFor();assert.equal(await text('dialogTitle'),'Repetições do pavimento');
 assert.deepEqual(await read(),['2','10','9']);
 await p.locator('#floorRepeat').fill('5');await p.locator('#dialogSubmit').click();await moved('Pavimento tipo 1: do 2º ao 10º, conta 5 vezes no total.');
 assert.equal(await text('floorScope'),'Pavimento tipo 1 · 2º ao 10º ×5');assert.deepEqual((await table()).at(-1),['Total · Pavimento tipo 1 · 2º ao 10º ×5','10','0']);
 assert.deepEqual(await chips(),['do 2º ao 10º']);assert.match(await about(),/^Pavimento tipo: a mesma planta vale para 5 dos pavimentos do 2º ao 10º\./);
 assert.deepEqual((await options()).slice(5),['Pavimento tipo 1 · 2º ao 10º ×5']);assert.equal(await text('repeatBtn'),'×5');
 assert.equal(await p.locator('#floorFilter').inputValue(),'Pavimento tipo 1');
 // Ler na planta brings back what the title says; nothing changes before Salvar. The name is the same.
 await p.locator('#repeatBtn').click();await p.locator('#tipoReadBtn').click();
 await p.waitForFunction(()=>$('tipoRead').textContent.includes('PAVIMENTO TIPO 1'));assert.deepEqual(await read(),['2','10','9']);
 assert.match(await text('tipoRead'),/^Lido no título da planta: “PLANTA DO PAVIMENTO TIPO 1/);assert.equal(await p.locator('#tipoRenameRow').isHidden(),true);
 await p.keyboard.press('Escape');await p.waitForFunction(()=>!$('dialog').open);assert.deepEqual((await options()).slice(5),['Pavimento tipo 1 · 2º ao 10º ×5']);
 // The matrix has one column for it, and the Total counts it five times.
 await p.locator('#floorFilter').selectOption('*');await p.locator('#matrixBtn').click();
 assert.deepEqual((await table())[0],['SDAI','Subsolo\u00a01','Casa de bombas','Térreo','Pavimento\u00a01 ×3','Tipo\u00a01 2º ao 10º ×5','Total']);
 assert.deepEqual((await table()).find(row=>row[0]==='Detector de fumaça'),['Detector de fumaça','0','0','3','2+1','2','19+3']);
 await p.locator('#matrixBtn').click();
 const [,,typed]=await download();
 assert.deepEqual(typed.floors.map(f=>[f.pavimento,f.repeticoes,f.intervalo]),[['Subsolo 1',1,null],['Casa de bombas',1,null],['Térreo',1,null],['Pavimento 1',3,null],['Pavimento tipo 1',5,{de:2,ate:10}]]);
 assert.equal(typed.items.find(i=>i.external_item_id==='SDAI-001').quantity,19);
 assert.equal(typed.floor_number,null);
 // Counted once again, it is a floor like the others: no note above the table.
 await p.locator('#floorFilter').selectOption('Pavimento tipo 1');await p.locator('#repeatBtn').click();await p.locator('#floorRepeat').waitFor();
 await p.locator('#tipoFrom').fill('');await p.locator('#tipoTo').fill('');await p.locator('#floorRepeat').fill('1');await p.locator('#dialogSubmit').click();
 await moved('Pavimento tipo 1: conta uma vez.');
 assert.deepEqual((await options()).slice(4),['Pavimento 1 ×3','Pavimento tipo 1']);assert.equal(await p.locator('#summary .tipo-note').count(),0);
 // A plant in the plain 'Pavimento tipo': Ler na planta fills in the floors and offers the name in its title.
 await p.evaluate(()=>Bauen.moveToFloor(state.files.find(f=>f.name.includes('TIP1')).id,{pavimento:'Pavimento tipo'}));await moved(`${names[4]}: Pavimento tipo.`);
 await p.locator('#floorFilter').selectOption('Pavimento tipo');await p.locator('#repeatBtn').click();await p.locator('#tipoReadBtn').click();
 await p.waitForFunction(()=>!$('tipoRenameRow').hidden);assert.deepEqual(await read(),['2','10','9']);
 assert.equal(await text('tipoRenameText'),'Chamar o pavimento de Pavimento tipo 1, como na planta');assert.equal(await p.locator('#tipoRename').isChecked(),true);
 await p.locator('#dialogSubmit').click();await moved('Pavimento tipo agora é Pavimento tipo 1: do 2º ao 10º, conta 9 vezes no total.');
 // The filter follows the new name, on its first floor, and the floors it serves are buttons above the table.
 assert.equal(await p.locator('#floorFilter').inputValue(),'Pavimento tipo 1|2');assert.equal(await text('floorScope'),'Pavimento 2 (Tipo 1)');
 assert.deepEqual(await options(),['Todos os pavimentos','Subsolo 1','Casa de bombas','Térreo','Pavimento 1 ×3',...storeys]);
 assert.deepEqual(await chips(),storeys.map(name=>name.replace('Pavimento ','')+'º'));assert.deepEqual(await pressed(),['2º']);
 // All floors: the typical floor is a folder, with the total of all its floors and, inside, one row for each
 // floor it serves, closed until opened, since they all have the same plant. No floor repeats its name.
 await p.locator('#floorFilter').selectOption('*');
 const levels=()=>p.locator('#summary .fold').allTextContents();
 const folder=async()=>{const rows=await table();return rows.slice(rows.findIndex(row=>row[0].startsWith('Tipo 1 ')));};
 assert.deepEqual(await levels(),['Subsolo 1','Casa de bombas','Térreo','Pavimento 1','Tipo 1',...storeys]);
 assert.deepEqual(await p.locator('#summary .badge.repeat').allTextContents(),['×3','2º ao 10º']);
 assert.deepEqual(await folder(),[['Tipo 1 2º ao 10º','18','0'],...storeys.map(name=>[name,'2','0']),['Total do projeto','28','4']]);
 assert.equal(await p.locator('#summary .warn').count(),0);
 // A floor opens on what the plant has; the folder closes on its total, which still goes into the project's.
 await p.locator('[data-fold="Pavimento tipo 1|Pavimento 5"]').click();
 assert.deepEqual((await folder()).slice(4,6),[['Pavimento 5','2','0'],['Detector de fumaça','2','0']]);
 assert.equal(await p.evaluate(()=>document.activeElement.dataset.fold),'Pavimento tipo 1|Pavimento 5');
 await p.keyboard.press('Enter');assert.deepEqual((await folder()).slice(4,6),[['Pavimento 5','2','0'],['Pavimento 6','2','0']]);
 await p.locator('[data-fold="Pavimento tipo 1"]').click();assert.deepEqual(await folder(),[['Tipo 1 2º ao 10º','18','0'],['Total do projeto','28','4']]);
 assert.equal(await p.locator('[data-fold="Pavimento tipo 1"]').getAttribute('aria-expanded'),'false');
 await p.keyboard.press('Enter');assert.equal((await folder()).length,11);
 // The matrix splits it as well: a column for each floor it serves, each with the plant, which says whose plant
 // it is. The Total counts them all, nine times the plant.
 await p.locator('#matrixBtn').click();
 assert.deepEqual((await table())[0],['SDAI','Subsolo\u00a01','Casa de bombas','Térreo','Pavimento\u00a01 ×3',...storeys.map(name=>name.replace(' ','\u00a0')),'Total']);
 assert.deepEqual((await table()).find(row=>row[0]==='Detector de fumaça'),['Detector de fumaça','0','0','3','2+1',...storeys.map(()=>'2'),'27+3']);
 assert.deepEqual((await table()).at(-1),['Total','0','1','3+1','2+1',...storeys.map(()=>'2'),'28+4']);
 assert.equal(await p.locator('#summary thead th').nth(8).getAttribute('title'),'Pavimento 5: planta do Pavimento tipo 1, do 2º ao 10º');
 await p.locator('#matrixBtn').click();
 // The same floor with its own plant and in the typical floor is pointed out. In the filter and in the matrix,
 // the one of the typical floor says so.
 await p.locator('#floorFilter').selectOption('Pavimento tipo 1|2');await p.locator('#repeatBtn').click();await p.locator('#tipoFrom').fill('1');
 assert.equal(await p.locator('#floorRepeat').inputValue(),'10');await p.locator('#dialogSubmit').click();await moved('Pavimento tipo 1: do 1º ao 10º, conta 10 vezes no total.');
 const twice=['Pavimento 1 ×3','Pavimento 1 (Tipo 1)',...storeys];
 assert.deepEqual((await options()).slice(4),twice);assert.equal(await text('floorScope'),'Pavimento 2 (Tipo 1)');
 await p.locator('#floorFilter').selectOption('*');
 assert.equal(await p.locator('#summary .warn').textContent(),'O Pavimento 1 está na planta própria e no Pavimento tipo 1 (1º ao 10º): confira para não contar duas vezes.');
 assert.deepEqual((await levels()).slice(3,7),['Pavimento 1','Tipo 1','Pavimento 1','Pavimento 2']);
 await p.locator('#matrixBtn').click();assert.deepEqual((await table())[0].slice(4,7),['Pavimento\u00a01 ×3','Pavimento\u00a01 (Tipo\u00a01)','Pavimento\u00a02']);await p.locator('#matrixBtn').click();
 // Everything above was saved.
 await p.reload();await p.waitForFunction(()=>state.files.length===5&&!state.busy);assert.deepEqual((await groups()).map(([name,count])=>[name,count]),[['Subsolo 1',1],['Casa de bombas',1],['Térreo',1],['Pavimento 1',1],['Pavimento tipo 1',1]]);
 await p.waitForFunction(()=>$('summary').textContent.includes('Total de 3 pavimentos'));assert.deepEqual((await options()).slice(4),twice);
 assert.deepEqual(errors,[]);
 console.log('PASS: floor suggestion at import, discipline folders, groups, menu, dragging, own floors, subtotals, matrix, filter, filtered export, repeated floor, typical floor read at import, its floors one by one in the filter and as buttons above the table, one floor alone and its export, the typical floor as a folder in all floors and a column per floor in the matrix, edit, reading and the name in the title, the same floor twice, and reload.');
}
main().catch(e=>{console.error(e);process.exitCode=1;}).finally(async()=>{if(browser)await browser.close();if(server&&server.exitCode===null){server.kill();await new Promise(r=>server.once('exit',r));}fs.rmSync(tmp,{recursive:true,force:true});});
