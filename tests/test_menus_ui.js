// One place for each action: rail, toolbar, the three groups of the tools, their windows and Ctrl+K.
const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),net=require('node:net');
const {spawn,spawnSync}=require('node:child_process'),assert=require('node:assert/strict');
const {chromium}=require('playwright'),support=require('./browser_support'),root=path.resolve(__dirname,'..');
const python=process.env.BAUEN_PYTHON||'python',tmp=fs.mkdtempSync(path.join(os.tmpdir(),'bauen-menus-'));
let server,browser;
async function main(){
 const plant=path.join(tmp,'SDAI-EX-1005-TER-R00.pdf');
 const made=spawnSync(python,['-c',`
import fitz,sys
with fitz.open() as d:
 p=d.new_page(width=400,height=300);p.draw_rect(fitz.Rect(40,40,60,60));p.insert_text((38,72),'AC',fontsize=8);d.save(sys.argv[1])
`,plant],{encoding:'utf8'});
 assert.equal(made.status,0,made.stderr);
 const socket=net.createServer();await new Promise(r=>socket.listen(0,'127.0.0.1',r));const port=socket.address().port;await new Promise(r=>socket.close(r));
 server=spawn(python,['-u','run.py','--no-browser','--port',String(port),'--data-dir',path.join(tmp,'data')],{cwd:root,stdio:['ignore','pipe','pipe'],env:{...process.env,QTO_COFRE:'memoria'}});
 let logs='';server.stdout.on('data',d=>logs+=d);server.stderr.on('data',d=>logs+=d);
 const url='http://127.0.0.1:'+port;
 for(let i=0;i<100;i++){try{if((await fetch(url+'/api/v1/health')).ok)break;}catch{}if(server.exitCode!==null)throw Error(logs);await new Promise(r=>setTimeout(r,100));}
 browser=await chromium.launch({headless:true,...(process.env.CHROMIUM_EXECUTABLE?{executablePath:process.env.CHROMIUM_EXECUTABLE,args:['--no-sandbox','--disable-dev-shm-usage','--no-zygote','--disable-gpu']}: {})});
 const p=await browser.newPage({viewport:{width:1440,height:900}}),errors=[];await support(p);
 // Ctrl+S asks where to save the backup .bak; here the person closes that window (tested in test_backup_ui.js).
 await p.addInitScript(()=>{window.showSaveFilePicker=async()=>{throw new DOMException('fechou','AbortError');};});
 p.on('pageerror',e=>errors.push(e.message));p.on('response',r=>{if(r.status()>=400&&!r.url().endsWith('/favicon.ico'))errors.push(r.status()+': '+r.url());});
 const text=id=>p.locator('#'+id).textContent(),seen=id=>p.locator('#'+id).isVisible(),idle=()=>p.waitForFunction(()=>!state.busy);
 const opened=title=>p.waitForFunction(t=>!state.busy&&$('dialog').open&&$('dialogTitle').textContent===t,title),close=()=>p.evaluate(()=>$('dialog').close());
 const tool=async id=>{await p.locator('#toolsMenuBtn').click();await p.locator('#'+id).click();await idle();};
 const labels=selector=>p.locator(selector).evaluateAll(list=>list.map(b=>(b.querySelector('.badge')?b.firstChild.textContent:b.textContent).trim()||b.title));
 const command=async words=>{await p.keyboard.press('Control+k');await p.locator('#commandSearch').fill(words);await p.keyboard.press('Enter');await idle();};
 await p.goto(url);await p.waitForFunction(()=>state.catalog.length>0);await idle();

 // What is on the screen, and where.
 assert.deepEqual(await labels('.nav-rail button'),['Projetos e arquivos','Ajuda']);
 assert.deepEqual(await labels('.toolbar .tabs button,.toolbar>button,.toolbar>.split>button'),['Navegar (V)','Marcar','Selecionar pontos (S)','Levantamento automático','Mais opções do levantamento','Ferramentas']);
 const tools=await labels('#toolsMenu>*');
 assert.deepEqual(tools,['Busca','Buscar iguais','Símbolo + texto','Precisão','Áreas excluídas','Biblioteca','Cadastrar equipamento','Juntar equipamentos','Arquivo','Gerenciar plantas e projetos','Detalhes do arquivo']);

 // Without a plant, every tool says what is missing and opens the panel. The only import buttons, of plants and
 // of a folder, are in the middle.
 for(const id of ['autoBtn','symbolTextBtn','qualityBtn','zonesBtn','infoBtn']){
  await tool(id);assert.match(await text('toast'),/^Crie um projeto/,id);assert.equal(await seen('sidebar'),true,id);
  await p.keyboard.press('Escape');assert.equal(await seen('sidebar'),false);
 }
 assert.equal(await p.evaluate(()=>document.activeElement.id),'railProject');
 await p.locator('#railProject').click();assert.equal(await p.locator('#railProject').getAttribute('aria-expanded'),'true');
 assert.deepEqual([await seen('emptyImport'),await seen('emptyFolder'),await seen('uploadBtn'),await seen('folderBtn'),await p.locator('#sheetsBtn').count()],[true,true,false,false,0]);
 await p.locator('#railProject').click();assert.equal(await seen('sidebar'),false);
 await p.locator('#emptyImport').click();await p.locator('#projectName').fill('Menus');await p.locator('#dialogSubmit').click();await p.waitForFunction(()=>state.project&&!state.busy&&!$('dialog').open);
 await support.importPlant(p,plant);await p.waitForFunction(()=>state.file?.status==='ready'&&!state.busy);
 await p.locator('#railProject').click();assert.deepEqual([await seen('emptyImport'),await seen('emptyFolder'),await seen('uploadBtn'),await seen('folderBtn')],[false,false,true,true]);
 await p.locator('.sheet-close').click();await p.waitForFunction(()=>!state.file&&!state.busy);
 assert.deepEqual([await seen('noPlant'),await seen('emptyImport'),await seen('emptyFolder'),await seen('uploadBtn'),await seen('folderBtn')],[true,false,false,true,true]);
 await p.locator('#files .file').click();await p.waitForFunction(()=>state.file&&!state.busy);

 // Each tool opens its own window, and none of them repeats another one.
 for(const [id,title] of [['autoBtn','Buscar iguais'],['symbolTextBtn','Símbolo + texto'],['qualityBtn','Precisão'],['zonesBtn','Áreas excluídas'],['newCategory','Cadastrar equipamento'],['manageFilesBtn','Gerenciar plantas e projetos'],['infoBtn','Detalhes do arquivo']]){
  await tool(id);await opened(title);await close();
 }
 // Meus símbolos fica escondido no BQ, em Avançado: o levantamento já usa as amostras sozinho.
 assert.deepEqual(await labels('#viewMenu .menu-label'),['Aparência','Dados','Inteligência artificial','Avançado']);
 await p.locator('#viewMenuBtn').click();await p.locator('#symbolsBtn').click();await idle();await opened('Meus símbolos');await close();
 await tool('manageFilesBtn');await opened('Gerenciar plantas e projetos');await p.locator('#manageProjects').click();await p.locator('#renameProject').waitFor();await idle();
 await p.locator('#managePlants').click();await p.locator('[data-rename-file]').waitFor();await idle();await close();

 // Precision keeps both values of the project, and the other windows only show them.
 await tool('qualityBtn');await p.locator('#autoScore').evaluate(e=>{e.value=80;e.dispatchEvent(new Event('input',{bubbles:true}));});
 assert.equal(await text('autoScoreValue'),'80%');await p.locator('#projectThreshold').fill('95');await p.locator('#dialogSubmit').click();await p.waitForFunction(()=>!$('dialog').open);
 await p.reload();await p.waitForFunction(()=>state.file&&!state.busy);
 await tool('autoBtn');assert.match(await text('dialogContent'),/Sensibilidade de 80%/);assert.equal(await p.locator('#dialogContent input[type=range]').count(),0);await close();
 await p.locator('#surveyBtn').click();await opened('Levantamento automático');assert.equal(await text('surveyThreshold'),'95%');
 assert.doesNotMatch(await text('dialogContent'),/Baixar exemplos/);await close();
 // Examples saved by the old pilot are still there, next to the agents that may use them.
 await p.evaluate(()=>api(`/files/${state.file.id}/pilot-labels`,{method:'POST',body:JSON.stringify({page:0,category_id:'SDAI-001',label:'positive',box:{x:.1,y:.13,width:.05,height:.07}})}));
 await p.locator('#surveyBtn').click();await opened('Levantamento automático');assert.match(await text('dialogContent'),/guarda 1 exemplo conferido/);await close();

 // Symbol + text also checks what is already marked, with the labels of the project.
 await tool('symbolTextBtn');assert.equal(await seen('textRuleSave'),false);await p.locator('#symbolTextTask').selectOption('conferir');
 await p.locator('#dialogSubmit').click();await p.waitForFunction(()=>/Guarde pelo menos uma etiqueta/.test($('toast').textContent)&&!$('dialogSubmit').disabled);
 await p.locator('#symbolTextPattern').fill('ac');await p.locator('#symbolTextCategory').selectOption('SDAI-003');await p.locator('#textRuleSave').click();
 await p.locator('[data-toggle-rule="AC"]').waitFor();await p.waitForFunction(()=>!$('dialogSubmit').disabled);
 await p.locator('#symbolTextColor').selectOption('gray');await p.locator('#symbolTextOcr').uncheck();await p.locator('#dialogSubmit').click();
 await opened('Conferência das etiquetas');assert.match(await text('dialogContent'),/A prévia não alterou o levantamento/);await close();
 assert.equal(await p.evaluate(()=>state.marks.length),0);

 // Ctrl+K uses the names of the menu and finds an action by any of its words.
 await p.keyboard.press('Control+k');const names=await labels('#commandResults button span');await p.keyboard.press('Escape');
 assert.equal(new Set(names).size,names.length);
 for(const name of ['Projetos e arquivos','Novo projeto','Importar planta'])assert.ok(!names.includes(name),name);   // Só no painel lateral.
 for(const name of tools.filter(name=>!['Busca','Biblioteca','Arquivo'].includes(name)))assert.ok(names.includes(name),name);
 await command('projetos gerenciar');await opened('Gerenciar plantas e projetos');await close();
 await command('salvar projeto');await p.waitForFunction(()=>/^Projeto salvo às/.test($('toast').textContent)&&!state.busy);assert.match(await text('toast'),/O backup \.bak não foi salvo\.$/);
 await command('marcar');assert.equal(await p.evaluate(()=>state.mode),'count');await p.keyboard.press('Escape');assert.equal(await p.evaluate(()=>state.mode),'pan');
 await p.keyboard.press('e');assert.equal(await p.evaluate(()=>state.mode),'erase');await p.keyboard.press('Escape');
 await p.locator('#reviewToggle').click();await command('quantidades');assert.equal(await seen('quantitiesPane'),true);

 // A narrow window: the toolbar stays in one line, and marking takes the floating panel out of the way.
 await p.setViewportSize({width:1280,height:800});await p.evaluate(()=>setSidebarCollapsed(false));await p.waitForTimeout(100);
 assert.ok(await p.locator('.toolbar').evaluate(e=>e.offsetHeight)<60);
 await p.setViewportSize({width:900,height:700});await p.evaluate(()=>{setSidebarCollapsed(true);setReviewCollapsed(false);});
 await p.locator('[data-mode=count]').evaluate(b=>b.click());assert.equal(await seen('reviewPanel'),false);
 assert.deepEqual(errors,[]);
 console.log('PASS: rail, toolbar and tools with one place per action, single import button, merged windows, project precision, old examples, labels, Ctrl+K and narrow screens.');
}
main().catch(e=>{console.error(e);process.exitCode=1;}).finally(async()=>{if(browser)await browser.close();if(server&&server.exitCode===null){server.kill();await new Promise(r=>server.once('exit',r));}fs.rmSync(tmp,{recursive:true,force:true});});
