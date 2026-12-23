// Many plants at once: several files, a whole folder or files dropped on the window, checked in one list.
const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),net=require('node:net');
const {spawn,spawnSync}=require('node:child_process'),assert=require('node:assert/strict');
const {chromium}=require('playwright'),support=require('./browser_support'),root=path.resolve(__dirname,'..');
const python=process.env.BAUEN_PYTHON||'python',tmp=fs.mkdtempSync(path.join(os.tmpdir(),'bauen-import-many-'));
let server,browser;
async function main(){
 const files=path.join(tmp,'arquivos'),folder=path.join(tmp,'pasta'),inner=path.join(folder,'sub');fs.mkdirSync(inner,{recursive:true});fs.mkdirSync(files);
 const names=['memorial.pdf','SDAI-EX-2001-PV2-R00.pdf','SDAI-EX-2001-PV3-R00.pdf','SDAI-EX-2001-PV10-R00.pdf','SDAI-EX-2001-SS1-R00.pdf','SDAI-EX-2001-TER-R00.pdf','SDAI-EX-2001-TIP1-R00.pdf'];
 const dropped=['SDAI-EX-2001-PV4-R00.pdf','SDAI-EX-2001-PV5-R00.pdf','SDAI-EX-2001-PV6-R00.pdf'];
 const made=spawnSync(python,['-c',`
import fitz,sys
for n,name in enumerate(sys.argv[1:]):
 with fitz.open() as d:
  p=d.new_page(width=400,height=300);p.draw_rect(fitz.Rect(40,40,120+n,90))
  if 'TIP1' in name:p.insert_text((40,250),'PLANTA DO PAVIMENTO TIPO 1',fontsize=10);p.insert_text((40,264),'(3\\u00ba AO 9\\u00ba PAVIMENTO)',fontsize=10)
  d.save(name)
`,...names.map(name=>path.join(files,name)),path.join(inner,'SDAI-EX-2001-COB-R00.pdf'),path.join(folder,'SDAI-EX-2001-TER-R00.pdf'),...dropped.map(name=>path.join(tmp,name))],{encoding:'utf8'});
 assert.equal(made.status,0,made.stderr);
 // The folder brings a copy of the ground floor under the same name; its content differs, the name tells.
 fs.writeFileSync(path.join(files,'quebrado.pdf'),'não é um PDF');fs.writeFileSync(path.join(files,'leia-me.txt'),'notas');fs.writeFileSync(path.join(inner,'notas.txt'),'notas');
 const socket=net.createServer();await new Promise(r=>socket.listen(0,'127.0.0.1',r));const port=socket.address().port;await new Promise(r=>socket.close(r));
 server=spawn(python,['-u','run.py','--no-browser','--port',String(port),'--data-dir',path.join(tmp,'data')],{cwd:root,stdio:['ignore','pipe','pipe'],env:{...process.env,QTO_COFRE:'memoria'}});
 let logs='';server.stdout.on('data',d=>logs+=d);server.stderr.on('data',d=>logs+=d);
 const url='http://127.0.0.1:'+port;
 for(let i=0;i<100;i++){try{if((await fetch(url+'/api/v1/health')).ok)break;}catch{}if(server.exitCode!==null)throw Error(logs);await new Promise(r=>setTimeout(r,100));}
 browser=await chromium.launch({headless:true,...(process.env.CHROMIUM_EXECUTABLE?{executablePath:process.env.CHROMIUM_EXECUTABLE,args:['--no-sandbox','--disable-dev-shm-usage','--no-zygote','--disable-gpu']}: {})});
 const p=await browser.newPage({viewport:{width:1440,height:1000}}),errors=[];await support(p);
 // The broken file answers 400 on purpose; any other failure is an error.
 p.on('pageerror',e=>errors.push(e.message));p.on('response',r=>{if(r.status()>=400&&!r.url().endsWith('/favicon.ico')&&!(r.status()===400&&r.request().method()==='POST'))errors.push(r.status()+': '+r.url());});
 const text=id=>p.locator('#'+id).textContent(),seen=id=>p.locator('#'+id).isVisible(),moved=name=>p.waitForFunction(text=>$('toast').textContent===text,name);
 const rows=()=>p.locator('#dialogContent tbody tr').evaluateAll(list=>list.map(row=>[row.querySelector('b').textContent,row.querySelector('small').textContent,row.querySelector('.import-floor').value,row.querySelector('.import-pick input').checked]));
 const groups=()=>p.locator('#files .floor').evaluateAll(list=>list.map(g=>[g.querySelector('summary span').textContent,[...g.querySelectorAll('.plant')].map(row=>row.querySelector('.file-info').firstChild.textContent)]));
 const row=name=>p.locator('#dialogContent tbody tr',{hasText:name});
 await p.goto(url);await p.waitForFunction(()=>state.catalog.length>0);
 await p.locator('#emptyImport').click();await p.locator('#projectName').fill('Prédio');await p.locator('#dialogSubmit').click();await p.waitForFunction(()=>state.project&&!state.busy&&!$('dialog').open);

 // An empty project imports from the middle of the screen: plants or a whole folder.
 assert.deepEqual([await seen('emptyImport'),await seen('emptyFolder'),await p.locator('#importRow').evaluate(row=>row.hidden)],[true,true,true]);
 // One file asks its floor as before.
 await p.locator('#fileInput').setInputFiles(path.join(files,names[1]));await p.locator('#floorName').waitFor();
 assert.equal(await text('dialogTitle'),'Importar planta');await p.keyboard.press('Escape');await p.waitForFunction(()=>!$('dialog').open);

 // Several files: one list, the plants in the order of their names (PV2 before PV10), each with the floor
 // read from the name. What is not a plant is left out and said.
 await p.locator('#fileInput').setInputFiles([...names,'quebrado.pdf','leia-me.txt'].map(name=>path.join(files,name)));
 await p.locator('#importAll').waitFor();
 assert.equal(await text('dialogTitle'),'Importar 8 plantas');
 assert.match(await text('dialogContent'),/1 arquivo ficou de fora: só entram PDF, DXF e DWG \(leia-me\.txt\)\./);
 assert.deepEqual(await rows(),[
  ['memorial.pdf','O nome não indica o pavimento','',true],['quebrado.pdf','O nome não indica o pavimento','',true],
  [names[1],'','Pavimento 2',true],[names[2],'','Pavimento 3',true],[names[3],'','Pavimento 10',true],
  [names[4],'','Subsolo 1',true],[names[5],'','Térreo',true],[names[6],'','Pavimento tipo 1',true]]);
 assert.equal(await text('dialogSubmit'),'Importar 8 plantas');
 // The box in the header ticks or unticks them all; with none, there is nothing to import.
 await p.locator('#importAll').click();assert.equal(await p.locator('#dialogSubmit').isDisabled(),true);assert.equal(await text('dialogSubmit'),'Importar');
 await p.locator('#importAll').click();assert.equal(await text('dialogSubmit'),'Importar 8 plantas');
 await row(names[2]).locator('.import-pick input').uncheck();assert.equal(await text('dialogSubmit'),'Importar 7 plantas');
 assert.equal(await p.locator('#importAll').evaluate(box=>box.indeterminate),true);
 // Outro… asks the name of a new floor, needed to import.
 await row('memorial.pdf').locator('.import-floor').selectOption('*');
 const other=row('memorial.pdf').locator('.import-new');assert.equal(await other.isVisible(),true);assert.equal(await p.evaluate(()=>document.activeElement.classList.contains('import-new')),true);
 await p.locator('#dialogSubmit').click();assert.equal(await p.locator('#dialog').isVisible(),true,'the new floor needs a name');
 await other.fill('Casa de máquinas');
 // One after the other: what came in, what did not and why. The broken file is left out with the reason.
 await p.locator('#dialogSubmit').click();
 await p.waitForFunction(()=>!state.busy&&$('dialog').open&&$('dialogTitle').textContent==='Importar plantas');
 assert.match(await text('dialogContent'),/^6 plantas importadas de 7\.Não entraram:quebrado\.pdf: Não foi possível ler o arquivo/);
 assert.equal(await seen('busyStop'),false);
 // The plant at the top of the list, the lowest floor, is open; on a wide screen the list stays open to
 // check the floors, all of them in the building's order.
 assert.equal(await p.evaluate(()=>state.file.name),names[4]);
 await p.locator('#dialogSubmit').evaluate(button=>button.hidden).then(hidden=>assert.equal(hidden,true));
 await p.locator('#cancelDialog').click();
 // Then the typical floor read in its title, to confirm.
 await p.waitForFunction(()=>$('dialog').open&&$('dialogTitle').textContent==='Pavimento tipo na planta');
 assert.deepEqual(await p.evaluate(()=>['floorName','tipoFrom','tipoTo','floorRepeat'].map(id=>$(id).value)),['Pavimento tipo 1','3','9','7']);
 await p.locator('#dialogSubmit').click();await moved('Pavimento tipo 1: do 3º ao 9º, conta 7 vezes no total.');
 assert.deepEqual(await groups(),[['Subsolo 1',[names[4]]],['Térreo',[names[5]]],['Pavimento 2',[names[1]]],['Pavimento tipo 1',[names[6]]],['Pavimento 10',[names[3]]],['Casa de máquinas',['memorial.pdf']]]);
 // From now on the plants are imported from that panel: several, or a whole folder with its button.
 assert.deepEqual([await seen('emptyImport'),await seen('uploadBtn'),await seen('folderBtn')],[false,true,true]);

 // A whole folder, with its subfolders. A plant whose name the project already has starts unticked.
 const [chooser]=await Promise.all([p.waitForEvent('filechooser'),p.locator('#folderBtn').click()]);
 assert.equal(await chooser.element().evaluate(input=>input.id),'folderInput');
 await chooser.setFiles(folder);await p.locator('#importAll').waitFor();
 assert.equal(await text('dialogTitle'),'Importar 2 plantas');
 assert.match(await text('dialogContent'),/1 arquivo ficou de fora: só entram PDF, DXF e DWG \(notas\.txt\)\./);
 // The plants of the folder come before those of its subfolders.
 assert.deepEqual(await rows(),[['SDAI-EX-2001-TER-R00.pdf','pasta · Já está no projeto','Térreo',false],['SDAI-EX-2001-COB-R00.pdf','pasta/sub','Cobertura',true]]);
 await p.locator('#dialogSubmit').click();await moved('1 planta importada. Confira o pavimento dela na lista.');
 assert.deepEqual((await groups()).map(([name,plants])=>[name,plants.length]).slice(-2),[['Casa de máquinas',1],['Cobertura',1]]);

 // Dropped on the window: a notice while the files are over it, gone once they leave.
 const drop=async(type,list)=>p.evaluate(([type,list])=>{
  const data=new DataTransfer();for(const [name,bytes] of list)data.items.add(new File([Uint8Array.from(atob(bytes),c=>c.charCodeAt(0))],name,{type:'application/pdf'}));
  $('viewer').dispatchEvent(new DragEvent(type,{dataTransfer:data,bubbles:true,cancelable:true}));
 },[type,list]);
 const plants=dropped.map(name=>[name,fs.readFileSync(path.join(tmp,name)).toString('base64')]);
 await drop('dragover',plants);assert.equal(await seen('dropZone'),true);
 await p.waitForFunction(()=>$('dropZone').hidden);
 // A plant dragged inside the list carries no file: no notice.
 await p.evaluate(()=>{const data=new DataTransfer();data.setData('text/plain','x');$('viewer').dispatchEvent(new DragEvent('dragover',{dataTransfer:data,bubbles:true,cancelable:true}));});
 assert.equal(await seen('dropZone'),false);
 // Parar lets the plant on its way finish and leaves the others out, said in the end.
 let release,arrived;const gate=new Promise(r=>release=r),first=new Promise(r=>arrived=r);
 await p.route('**/api/v1/projects/*/files',async route=>{if(route.request().method()==='POST'){arrived();await gate;}await route.continue();});
 await drop('drop',plants);await p.locator('#importAll').waitFor();
 assert.deepEqual((await rows()).map(([name,,floor])=>[name,floor]),[[dropped[0],'Pavimento 4'],[dropped[1],'Pavimento 5'],[dropped[2],'Pavimento 6']]);
 await p.locator('#dialogSubmit').click();await first;
 assert.equal(await text('busyText'),`Importando 1 de 3: ${dropped[0]}`);
 await p.locator('#busyStop').click();assert.equal(await text('busyText'),'Parando depois desta planta…');
 release();
 await p.waitForFunction(()=>!state.busy&&$('dialog').open&&$('dialogTitle').textContent==='Importar plantas');
 assert.equal(await text('dialogContent'),`1 planta importada de 3.Ficaram de fora 2 plantas, porque a importação foi parada: ${dropped[1]}, ${dropped[2]}.`);
 await p.locator('#cancelDialog').click();await p.unroute('**/api/v1/projects/*/files');
 assert.equal(await p.evaluate(names=>names.map(name=>state.files.some(f=>f.name===name)),dropped).then(found=>found.join()),'true,false,false');
 assert.equal(await p.evaluate(name=>state.files.some(f=>f.name===name),names[2]),false,'the unticked plant stayed out');
 assert.deepEqual(errors,[]);
 console.log('PASS: one file asks as before; several files, a folder with subfolders and files dropped on the window go into one list with the floor read from each name; others left out; tick all, untick, new floor by name; one after the other with the reasons of what failed; the typical floor confirmed after; Parar.');
}
main().catch(e=>{console.error(e);process.exitCode=1;}).finally(async()=>{if(browser)await browser.close();if(server&&server.exitCode===null){server.kill();await new Promise(r=>server.once('exit',r));}fs.rmSync(tmp,{recursive:true,force:true});});
