// Item 34: Ctrl+S saves the backup .bak where the person chooses; Finalizar saves the spreadsheet and the
// .bak together in one folder, warns about points still to review and goes in the history; the .bak reopens.
const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),net=require('node:net');
const {spawn,spawnSync}=require('node:child_process'),assert=require('node:assert/strict');
const {chromium}=require('playwright'),support=require('./browser_support'),root=path.resolve(__dirname,'..');
const python=process.env.BAUEN_PYTHON||'python',tmp=fs.mkdtempSync(path.join(os.tmpdir(),'bauen-backup-'));
let server,browser;
async function main(){
 const plant=path.join(tmp,'SDAI-EX-2001-TER-R00.pdf');
 const made=spawnSync(python,['-c',`
import fitz,sys
with fitz.open() as d:
 p=d.new_page(width=400,height=300);p.draw_rect(fitz.Rect(40,40,120,90));d.save(sys.argv[1])
`,plant],{encoding:'utf8'});
 assert.equal(made.status,0,made.stderr);
 const socket=net.createServer();await new Promise(r=>socket.listen(0,'127.0.0.1',r));const port=socket.address().port;await new Promise(r=>socket.close(r));
 server=spawn(python,['-u','run.py','--no-browser','--port',String(port),'--data-dir',path.join(tmp,'data')],{cwd:root,stdio:['ignore','pipe','pipe'],env:{...process.env,QTO_COFRE:'memoria'}});
 let logs='';server.stdout.on('data',d=>logs+=d);server.stderr.on('data',d=>logs+=d);
 const url='http://127.0.0.1:'+port;
 for(let i=0;i<100;i++){try{if((await fetch(url+'/api/v1/health')).ok)break;}catch{}if(server.exitCode!==null)throw Error(logs);await new Promise(r=>setTimeout(r,100));}
 browser=await chromium.launch({headless:true,...(process.env.CHROMIUM_EXECUTABLE?{executablePath:process.env.CHROMIUM_EXECUTABLE,args:['--no-sandbox','--disable-dev-shm-usage','--no-zygote','--disable-gpu']}: {})});
 const p=await browser.newPage({viewport:{width:1440,height:1000},acceptDownloads:true}),errors=[];await support(p);
 // The save and folder windows of the browser, played by the test: what is written stays in window.saved.
 await p.addInitScript(()=>{
  window.saved={};window.asked=[];window.cancel=false;window.needsClick=false;
  const handle=name=>({name,createWritable:async()=>{const parts=[];return {write:async blob=>parts.push(blob),close:async()=>{const bytes=new Uint8Array(await new Blob(parts).arrayBuffer());let text='';for(const b of bytes)text+=String.fromCharCode(b);window.saved[name]=btoa(text);}};}});
  // needsClick: like Chrome when the first window took too long, the second asks for a new click.
  window.showSaveFilePicker=async options=>{
   window.asked.push(options.suggestedName);
   if(window.cancel)throw new DOMException('cancelado','AbortError');
   if(window.needsClick&&options.suggestedName.endsWith('.bak')){window.needsClick=false;throw new DOMException('Must be handling a user gesture to show a file picker.','SecurityError');}
   return handle(options.suggestedName);
  };
 });
 p.on('pageerror',e=>errors.push(e.message));p.on('response',r=>{if(r.status()>=400&&!r.url().endsWith('/favicon.ico'))errors.push(r.status()+': '+r.url());});
 const text=id=>p.locator('#'+id).textContent(),toast=pattern=>p.waitForFunction(source=>new RegExp(source).test($('toast').textContent)&&!state.busy,pattern.source,{timeout:10000}).catch(async e=>{throw Error(`Esperava ${pattern}; a mensagem foi: ${await p.locator('#toast').textContent()}`);});
 const saved=()=>p.evaluate(()=>Object.keys(window.saved));
 await p.goto(url);await p.waitForFunction(()=>state.catalog.length>0);
 await p.locator('#emptyImport').click();await p.locator('#projectName').fill('Obra Teste');await p.locator('#dialogSubmit').click();await p.waitForFunction(()=>state.project&&!state.busy&&!$('dialog').open);
 await support.importPlant(p,plant);await p.waitForFunction(()=>state.file?.status==='ready'&&!state.busy&&!$('dialog').open);
 // Two points: one confirmed, one still to review.
 await p.evaluate(async()=>{for(const [x,status] of [[.3,'confirmed'],[.6,'pending']])await api(`/files/${state.file.id}/marks`,{method:'POST',body:JSON.stringify({page:0,x,y:.5,category_id:state.catalog[0].id,status})});});

 // Ctrl+S asks where to save the .bak, named after the project with the date and the hour.
 await p.locator('#viewer').click({position:{x:5,y:5}});await p.keyboard.press('Control+s');
 await toast(/^Projeto salvo às \d\d:\d\d\. Backup salvo: Obra Teste \d{4}-\d\d-\d\d \d\dh\d\d\.bak\.$/);
 const [bakName]=await saved();assert.match(bakName,/^Obra Teste \d{4}-\d\d-\d\d \d\dh\d\d\.bak$/);
 assert.deepEqual(await p.evaluate(()=>window.asked),[bakName]);
 const bak=Buffer.from(await p.evaluate(name=>window.saved[name],bakName),'base64');assert.equal(bak.subarray(0,2).toString(),'PK');
 // Cancelled: the project is saved as always, without the backup.
 await p.evaluate(()=>{window.cancel=true;window.saved={};});await p.keyboard.press('Control+s');
 await toast(/^Projeto salvo às \d\d:\d\d\. O backup \.bak não foi salvo\.$/);assert.deepEqual(await saved(),[]);

 // Finalizar: the totals, the warning about what is still to review, the two names.
 // Finalizar is the main button of the toolbar, where Exportar was; the other exports are in the arrow beside it.
 assert.equal((await text('finishBtn')).trim(),'Finalizar');assert.equal(await p.locator('#finishBtn').getAttribute('title'),'Salva a planilha e o backup .bak do levantamento, com o mesmo nome, onde você escolher');
 await p.locator('#exportMenuBtn').click();assert.deepEqual(await p.locator('#exportMenu button').allTextContents(),['Exportar Excel','Exportar JSON']);await p.keyboard.press('Escape');
 await p.locator('#finishBtn').click();await p.waitForFunction(()=>$('dialog').open&&!state.busy);
 assert.equal(await text('dialogTitle'),'Finalizar levantamento');
 const content=await text('dialogContent');
 assert.match(content,/Obra Teste1 planta · 1 ponto confirmado/);assert.match(content,/Ainda há 1 ponto para revisar\. A planilha traz só os confirmados\./);
 const base=content.match(/(Obra Teste \d{4}-\d\d-\d\d \d\dh\d\d)\.xlsx/)[1];assert.match(content,new RegExp(base+'\\.bak'));
 assert.equal(await text('dialogSubmit'),'Salvar assim mesmo');assert.match(content,/a janela Salvar como do Windows abre duas vezes, na mesma pasta: primeiro para a planilha, depois para o backup/);
 // Salvar: one Save as window for the spreadsheet, then one for the .bak, both with the same name.
 await p.evaluate(()=>{window.asked=[];window.cancel=false;});
 await p.locator('#dialogSubmit').click();await toast(new RegExp(`^Levantamento finalizado\\. Salvos: ${base}\\.xlsx e ${base}\\.bak\\.$`));
 assert.deepEqual(await p.evaluate(()=>window.asked),[base+'.xlsx',base+'.bak']);
 assert.deepEqual((await saved()).sort(),[base+'.bak',base+'.xlsx']);
 const xlsx=Buffer.from(await p.evaluate(name=>window.saved[name],base+'.xlsx'),'base64');assert.equal(xlsx.subarray(0,2).toString(),'PK');
 const history=await p.evaluate(()=>api(`/projects/${state.project}/audit`));
 const finished=history.filter(h=>h.action==='project.finalize');assert.equal(finished.length,1,'Finalizar goes in the history');
 assert.deepEqual([JSON.parse(finished[0].after_json).confirmadas,JSON.parse(finished[0].after_json).pendentes],[1,1]);

 // When the browser wants a new click for the second window, a button finishes it.
 await p.evaluate(()=>{window.saved={};window.needsClick=true;$('toast').textContent='';});
 await p.locator('#finishBtn').click();await p.waitForFunction(()=>$('dialog').open&&!state.busy);
 await p.locator('#dialogSubmit').click();await p.waitForFunction(()=>$('dialogSubmit').textContent==='Salvar backup'&&!$('dialogSubmit').disabled);
 assert.match(await text('dialogContent'),/^Planilha salva: Obra Teste .*\.xlsx\.Falta o backup do levantamento\./);
 assert.equal((await p.evaluate(()=>api(`/projects/${state.project}/audit`))).filter(h=>h.action==='project.finalize').length,1,'not finished yet');
 await p.locator('#dialogSubmit').click();await toast(/^Levantamento finalizado\. Salvos: Obra Teste .*\.xlsx e Obra Teste .*\.bak\.$/);
 assert.equal((await saved()).length,2);

 // Without the Save as window (another browser), the two files go to Downloads.
 await p.evaluate(()=>{delete window.showSaveFilePicker;});
 await p.locator('#finishBtn').click();await p.waitForFunction(()=>$('dialog').open&&!state.busy);
 const downloads=[];p.on('download',d=>downloads.push(d.suggestedFilename()));
 await p.locator('#dialogSubmit').click();await toast(/, na pasta Downloads\.$/);
 for(let i=0;i<50&&downloads.length<2;i++)await p.waitForTimeout(100);
 assert.deepEqual(downloads.map(n=>n.replace(/ \d{4}-\d\d-\d\d \d\dh\d\d/,'')).sort(),['Obra Teste.bak','Obra Teste.xlsx']);

 // The .bak from Ctrl+S reopens in Importar projeto, as a copy beside the project.
 const bakPath=path.join(tmp,bakName);fs.writeFileSync(bakPath,bak);
 await p.evaluate(()=>$('manageFilesBtn').click());await p.waitForFunction(()=>$('dialog').open&&!state.busy);
 await p.locator('#manageProjects').click();await p.waitForFunction(()=>$('qtoSource')&&!state.busy);
 assert.equal(await p.locator('summary',{hasText:'Importar projeto'}).textContent(),'Importar projeto (.qto ou .bak)');
 await p.locator('summary',{hasText:'Importar projeto'}).click();
 await p.locator('#qtoSource').fill(`"${bakPath}"`);await p.locator('#previewProjectImport').click();
 await p.waitForFunction(()=>$('dialogTitle').textContent==='Importar projeto'&&!state.busy);
 assert.match(await text('dialogContent'),/Obra Teste1 planta · 2 ocorrências \(1 confirmada\).*já existe neste computador/s);
 await p.locator('#dialogSubmit').click();await p.waitForFunction(()=>state.projects.length===2&&!state.busy&&!$('dialog').open);
 assert.equal(await text('projectTitle'),'Obra Teste (cópia)');
 assert.deepEqual(errors,[]);
 console.log('PASS: Ctrl+S saves the backup .bak where chosen, or says it was not saved; Finalizar warns about points to review, saves the spreadsheet and the .bak with one name in two Save as windows (a button when the second needs a click), goes in the history and falls back to Downloads; the .bak reopens as a copy; no browser/HTTP errors.');
}
main().catch(e=>{console.error(e);process.exitCode=1;}).finally(async()=>{if(browser)await browser.close();if(server&&server.exitCode===null){server.kill();await new Promise(r=>server.once('exit',r));}fs.rmSync(tmp,{recursive:true,force:true});});
