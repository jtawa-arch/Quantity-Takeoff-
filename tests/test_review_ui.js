// Browser regression tests. Run with Playwright installed: node tests/test_review_ui.js
// Uses a local fixture API; no real projects or drawings are modified.
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const http=require('node:http');
const root=path.join(__dirname,'../bauen');
const catalog=[{id:'one',name:'Detector de fumaça endereçável com identificação longa',discipline:'SDAI',color:'#487fee'},{id:'two',name:'Acionador manual',discipline:'SDAI',color:'#e6ad34'}];
const file={id:'file',name:'Planta de teste',kind:'dxf',status:'ready',metadata:{pages:[{index:0,name:'Térreo',width:1000,height:700},{index:1,name:'Pavimento',width:1000,height:700}],layers:[{name:'SDAI'}]}};
let marks=Array.from({length:205},(_,i)=>({id:'m'+i,page:0,category_id:'one',block:'Equipamento '+(i+1),layer:'SDAI',source:'manual',note:'',attrs:{},x:.1+(i%10)*.08,y:.2+Math.floor(i/10)*.02,status:'pending',version:1}));
const patches=[];let patchDelay=0,refuse=null;
const server=http.createServer(async(req,res)=>{
 const url=new URL(req.url,'http://localhost'),p=url.pathname;
 const json=data=>{res.setHeader('Content-Type','application/json');res.end(JSON.stringify(data));};
 if(p==='/api/v1/projects')return json([{id:'project',name:'Projeto de teste'}]);
 if(p==='/api/v1/catalog')return json(catalog);
 if(p==='/api/v1/projects/project/files')return json([file]);
 if(p==='/api/v1/files/file/marks')return json(marks);
 if(p==='/api/v1/files/file/zones')return json([]);
 if(/^\/api\/v1\/files\/drawing-\d+\/(marks|zones)$/.test(p))return json([]);
 if(p==='/api/v1/projects/project/quantities'){
  const items=catalog.map(c=>({...c,confirmed:marks.filter(m=>m.category_id===c.id&&m.status==='confirmed').length,pending:marks.filter(m=>m.category_id===c.id&&m.status==='pending').length}));
  return json({items,floors:[{pavimento:'',files:1,items}],out_of_scope:3});
 }
 if(p==='/api/v1/marks'&&req.method==='PATCH'){
  let raw='';for await(const part of req)raw+=part;const body=JSON.parse(raw);
  if(patchDelay)await new Promise(resolve=>setTimeout(resolve,patchDelay));
  if(refuse){res.statusCode=400;const error=refuse;refuse=null;return json({error});}
  patches.push(body);
  for(const change of body.changes){const m=marks.find(m=>m.id===change.id);assert.equal(change.version,m.version);Object.assign(m,body.updates);m.version++;}
  return json({updated:body.changes.length});
 }
 if(p.endsWith('/drawing')){res.setHeader('Content-Type','image/svg+xml');return res.end('<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="700"><rect width="1000" height="700" fill="#edf0f3"/><path d="M60 60H940V640H60Z M400 60V400H940" fill="none" stroke="#5f6c79" stroke-width="3"/></svg>');}
 const target=path.join(root,p==='/'?'templates/index.html':p);
 if(!target.startsWith(root)||!fs.existsSync(target)){res.statusCode=404;return res.end();}
 res.setHeader('Content-Type',target.endsWith('.css')?'text/css':target.endsWith('.js')?'text/javascript':target.endsWith('.html')?'text/html':'image/png');res.end(fs.readFileSync(target));
});
(async()=>{
 await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
 const browser=await chromium.launch({headless:true,...(process.env.CHROMIUM_EXECUTABLE?{executablePath:process.env.CHROMIUM_EXECUTABLE,args:['--no-sandbox','--disable-dev-shm-usage','--no-zygote','--disable-gpu']}: {})});
 try{
  const page=await browser.newPage({viewport:{width:1440,height:1000}}),errors=[];await require('./browser_support')(page);
  page.on('pageerror',e=>errors.push(e.message));
  await page.goto(`http://127.0.0.1:${server.address().port}`);await page.waitForFunction(()=>document.querySelectorAll('[data-row]').length===200&&document.querySelector('#summary table'));
  // Quantities: the only discipline is the header; equipment and project total agree.
  assert.deepEqual(await page.locator('#summary tr').evaluateAll(rows=>rows.map(row=>[...row.cells].map(cell=>cell.textContent))),[
   ['SDAI','Conf.','Pend.'],[catalog[0].name,'0','205'],['Total do projeto','0','205'],
  ]);
  assert.match(await page.locator('#summary').textContent(),/3 marcações de outras disciplinas continuam guardadas/);
  await page.locator('#occurrencesTab').click();
  const bar=page.locator('#batchActions'),list=page.locator('#occurrences'),row=i=>page.locator(`[data-row="m${i}"]`);
  const selection=()=>page.evaluate(()=>[...state.selected].sort((a,b)=>a.slice(1)-b.slice(1)));
  const saved=()=>page.waitForFunction(()=>$('saveStatus').textContent==='Tudo salvo'&&$('busy').hidden&&!$('dialog').open);
  const current=()=>page.evaluate(()=>document.activeElement.id==='occurrences'&&$('occurrences').getAttribute('aria-activedescendant'));
  assert.equal(await bar.isVisible(),false);
  // Each item has two lines: name and state, then where it came from, without repeating the only discipline.
  const item=await row(0).evaluate(tr=>{const box=i=>tr.cells[i].getBoundingClientRect();return {name:box(0).toJSON(),state:box(1).toJSON(),details:box(3).toJSON(),text:tr.cells[3].textContent};});
  assert.ok(Math.abs((item.name.top+item.name.bottom)-(item.state.top+item.state.bottom))<4&&item.details.top>=item.name.bottom-1);
  assert.equal(item.text,'ManualEquipamento 1');
  // The bar appears with the selection, at the foot of the panel, and covers no item.
  await page.locator('[data-row=\"m0\"] td:first-child').click({modifiers:['Control']});
  assert.equal(await bar.isVisible(),true);assert.equal(await current(),'row-m0');
  assert.deepEqual(await bar.locator('button').evaluateAll(all=>all.map(b=>b.textContent.trim()||b.getAttribute('aria-label'))),['Confirmar','Excluir','Mais ações','Limpar seleção']);
  const foot=await page.evaluate(()=>{
   const pane=$('occurrencesPane'),bar=$('batchActions').getBoundingClientRect(),box=pane.getBoundingClientRect();
   pane.scrollTop=pane.scrollHeight;const last=$('moreRows').getBoundingClientRect(),fixed=$('batchActions').getBoundingClientRect();pane.scrollTop=0;
   return {height:bar.height,gap:box.bottom-bar.bottom,fixed:box.bottom-fixed.bottom,free:fixed.top-last.bottom};
  });
  assert.ok(foot.height<=56&&Math.abs(foot.gap)<1&&Math.abs(foot.fixed)<1&&foot.free>=0,JSON.stringify(foot));
  await page.locator('[data-row=\"m1\"] td:first-child').click({modifiers:['Control']});
  assert.equal(await page.locator('#selectionCount').textContent(),'2 selecionados');assert.equal(await current(),'row-m1');
  await page.evaluate(()=>renderCatalog('two'));
  async function action(id,updates,{menu=false,dialog=false}={}){
   const n=patches.length;if(menu)await page.locator('#batchMenuBtn').click();await page.locator('#'+id).click();
   if(dialog){await page.locator('#noteText').fill('Revisado em conjunto');await page.locator('#dialogSubmit').click();}
   await saved();
   assert.equal(patches.length,n+1);assert.deepEqual(patches.at(-1).updates,updates);
   assert.deepEqual(patches.at(-1).changes.map(m=>m.id),['m0','m1']);assert.deepEqual(await selection(),['m0','m1']);
  }
  await page.locator('#batchMenuBtn').click();
  assert.deepEqual(await page.locator('#batchMenu button').evaluateAll(all=>all.map(b=>b.textContent+(b.disabled?' (só com um item)':''))),['Reabrir','Observação','Aplicar equipamento ativo','Detalhes (só com um item)']);
  assert.ok(await page.evaluate(()=>$('batchMenu').getBoundingClientRect().bottom<=$('batchMenuBtn').getBoundingClientRect().top),'the menu opens above the bar');
  await page.keyboard.press('Escape');assert.deepEqual(await selection(),['m0','m1']);
  await action('classifyBtn',{category_id:'two'},{menu:true});
  await action('confirmBtn',{status:'confirmed'});assert.equal(await page.locator('#toast').textContent(),'2 ocorrências confirmadas. Ctrl+Z desfaz.');
  assert.equal(await page.evaluate(()=>document.activeElement.id),'occurrences');
  const repeated=patches.length;await page.locator('#confirmBtn').click();assert.match(await page.locator('#toast').textContent(),/Nada mudou/);assert.equal(patches.length,repeated);
  await action('rejectBtn',{status:'rejected'});
  await action('pendingBtn',{status:'pending'},{menu:true});
  await action('noteBtn',{note:'Revisado em conjunto'},{menu:true,dialog:true});
  await page.locator('[data-row=\"m1\"] td:first-child').click({modifiers:['Control']});assert.deepEqual(await selection(),['m0']);
  await page.locator('[data-row=\"m0\"] td:first-child').click({modifiers:['Control']});assert.equal(await bar.isVisible(),false);

  // Keyboard: arrows walk, Shift takes an interval, Esc clears, and C confirms instead of starting a count.
  await row(3).click();assert.deepEqual(await selection(),['m3']);
  await page.keyboard.press('ArrowDown');await page.keyboard.press('ArrowDown');assert.deepEqual(await selection(),['m5']);assert.equal(await current(),'row-m5');
  await page.keyboard.press('ArrowUp');assert.deepEqual(await selection(),['m4']);
  await page.keyboard.press('Shift+ArrowDown');await page.keyboard.press('Shift+ArrowDown');assert.deepEqual(await selection(),['m4','m5','m6']);
  await page.keyboard.press('Shift+ArrowUp');assert.deepEqual(await selection(),['m4','m5']);
  await row(9).click({modifiers:['Shift']});assert.deepEqual(await selection(),['m4','m5','m6','m7','m8','m9']);
  await row(2).click({modifiers:['Shift']});assert.deepEqual(await selection(),['m2','m3','m4']);
  await row(8).click({modifiers:['Control']});assert.deepEqual(await selection(),['m2','m3','m4','m8']);
  await row(10).click({modifiers:['Shift']});assert.deepEqual(await selection(),['m2','m3','m4','m8','m9','m10']);
  await page.keyboard.press('Escape');assert.deepEqual(await selection(),[]);assert.equal(await bar.isVisible(),false);
  await row(2).click();await page.keyboard.press('c');await saved();
  assert.deepEqual([patches.at(-1).updates,patches.at(-1).changes.map(m=>m.id)],[{status:'confirmed'},['m2']]);assert.equal(await page.evaluate(()=>state.mode),'pan');
  await page.keyboard.press('Delete');await saved();assert.deepEqual(patches.at(-1).updates,{status:'rejected'});assert.equal(marks[2].status,'rejected');

  // With the pending list, the next item takes the place of the one decided, however fast the keys come.
  await page.locator('#statusFilter').selectOption('pending');await row(3).click();
  patchDelay=150;const before=patches.length;
  for(const key of ['c','c','Delete','c'])await page.keyboard.press(key);
  assert.deepEqual(await selection(),['m7'],'the list does not wait for the server');
  await saved();patchDelay=0;
  assert.deepEqual(patches.slice(before).map(p=>[p.changes[0].id,p.updates.status]),[['m3','confirmed'],['m4','confirmed'],['m5','rejected'],['m6','confirmed']]);
  // Undo keeps the filter while it shows what came back.
  await page.evaluate(()=>{window.restored=[];const send=window.fetch;window.fetch=async(path,options)=>{
   if(!String(path).endsWith('/restore-marks'))return send(path,options);
   const changes=JSON.parse(options.body).changes,marks=changes.map(c=>{const m=state.marks.find(m=>m.id===c.id);return {...m,...c.values,version:m.version+1};});
   restored.push(...marks);return new Response(JSON.stringify({marks}),{headers:{'Content-Type':'application/json'}});
  };});
  await page.keyboard.press('Control+z');await page.waitForFunction(()=>restored.length===1&&!state.busy);
  assert.deepEqual(await selection(),['m6']);assert.equal(await page.locator('#statusFilter').inputValue(),'pending');
  Object.assign(marks[6],{status:'pending',version:marks[6].version+1});
  await page.keyboard.press('Control+y');await page.waitForFunction(()=>restored.length===2&&!state.busy);
  assert.equal(await page.locator('#statusFilter').inputValue(),'all','a filter that hides the change is removed');
  Object.assign(marks[6],{status:'confirmed',version:marks[6].version+1});
  // A change the server refuses goes back on the screen, selected.
  await row(7).click();refuse='Ocorrência em área excluída.';await page.keyboard.press('c');
  await page.waitForFunction(()=>$('saveStatus').textContent==='Alteração não salva');
  assert.equal(await page.locator('#toast').textContent(),'Ocorrência em área excluída.');
  assert.deepEqual(await page.evaluate(()=>[state.marks[7].status,state.marks[7].version,[...state.selected]]),['pending',marks[7].version,['m7']]);
  // The target centres the plan on the item and circles it, without changing the selection.
  await page.locator('[data-focus="m12"]').click();
  const target=await page.evaluate(()=>{const m=state.marks.find(m=>m.id==='m12'),v=state.view,ring=document.querySelector('#markers .spot');return {dx:v.x+v.w/2-m.x*state.baseW,dy:v.y+v.h/2-m.y*state.baseH,w:v.w,ring:[ring.getAttribute('cx')-m.x*state.baseW,ring.getAttribute('cy')-m.y*state.baseH],selected:[...state.selected],open:$('dialog').open};});
  assert.ok(Math.abs(target.dx)<.01&&Math.abs(target.dy)<.01&&target.w<=180,JSON.stringify(target));assert.deepEqual([target.ring,target.selected,target.open],[[0,0],['m7'],false]);
  await page.evaluate(()=>fit());
  // One item has its details in the menu.
  await page.locator('#batchMenuBtn').click();await page.locator('#detailsBtn').click();assert.match(await page.locator('#dialog').textContent(),/Detalhes da ocorrência[\s\S]*Equipamento 8/);await page.locator('#closeDialog').click();
  await page.locator('#clearBtn').click();

  await page.locator('#selectAll').check();assert.equal(await page.locator('#selectionCount').textContent(),'205 selecionados');
  const rejected=marks.filter(m=>m.status==='rejected').length;
  await page.locator('#rejectBtn').click();await saved();assert.equal(patches.at(-1).changes.length,205-rejected);
  await page.locator('#clearBtn').click();assert.equal(await bar.isVisible(),false);
  await page.locator('#statusFilter').selectOption('rejected');await page.locator('[data-row=\"m0\"] td:first-child').click({modifiers:['Control']});
  await page.locator('#batchMenuBtn').click();await page.locator('#pendingBtn').click();await saved();
  assert.equal(await page.locator('[data-row=\"m0\"]').count(),0);assert.equal(await bar.isVisible(),false,'what leaves the list leaves the selection');
  await page.locator('#statusFilter').selectOption('all');
  await page.evaluate(()=>{state.selected=new Set(['m204']);renderRows();});
  assert.equal(await page.locator('[data-row=\"m204\"]').count(),1);assert.equal(await bar.isVisible(),true);
  await page.locator('#search').fill('Equipamento 1');assert.equal(await bar.isVisible(),false);
  await page.locator('#search').fill('');
  await page.locator('[data-row=\"m0\"] td:first-child').click({modifiers:['Control']});
  await page.locator('#pageSelect').selectOption('1');assert.equal(await bar.isVisible(),false);
  await page.locator('#pageSelect').selectOption('0');await page.locator('[data-row=\"m0\"] td:first-child').click({modifiers:['Control']});
  const handle=page.locator('#reviewResizeHandle');
  async function drag(delta){const b=await handle.boundingBox();await page.mouse.move(b.x+3,b.y+100);await page.mouse.down();await page.mouse.move(b.x+3+delta,b.y+100,{steps:8});await page.mouse.up();}
  const beforeView=await page.evaluate(()=>({...state.view}));
  await drag(-140);
  const afterView=await page.evaluate(()=>({...state.view}));
  assert.equal(afterView.w,beforeView.w);assert.equal(afterView.x,beforeView.x);
  assert.ok(Math.abs((afterView.y+afterView.h/2)-(beforeView.y+beforeView.h/2))<.01);
  let width=await page.locator('#reviewPanel').evaluate(e=>e.offsetWidth);assert.equal(width,480);
  const start=await handle.boundingBox();await page.mouse.move(start.x+3,start.y+80);await page.mouse.down();await page.mouse.move(start.x-60,start.y+80);
  await page.keyboard.press('Escape');await page.mouse.up();
  assert.equal(await page.locator('#reviewPanel').evaluate(e=>e.offsetWidth),480);
  assert.equal(await page.locator('body').evaluate(e=>e.classList.contains('resizing-review')),false);
  await drag(-900);assert.equal(await page.locator('#reviewPanel').evaluate(e=>e.offsetWidth),600);
  await drag(900);assert.equal(await page.locator('#reviewPanel').evaluate(e=>e.offsetWidth),260);
  await handle.focus();await page.keyboard.press('ArrowLeft');assert.equal(await page.locator('#reviewPanel').evaluate(e=>e.offsetWidth),276);
  await page.keyboard.press('End');assert.equal(await page.locator('#reviewPanel').evaluate(e=>e.offsetWidth),600);
  await page.reload();await page.waitForFunction(()=>state.marks.length===205);
  assert.equal(await page.locator('#reviewPanel').evaluate(e=>e.offsetWidth),600);
  await page.locator('#reviewToggle').click();assert.equal(await handle.isVisible(),false);await page.locator('#reviewToggle').click();
  assert.equal(await page.locator('#reviewPanel').evaluate(e=>e.offsetWidth),600);
  await page.locator('#occurrencesTab').click();await page.locator('[data-row=\"m0\"] td:first-child').click({modifiers:['Control']});
  await page.locator('#focusBtn').click();assert.equal(await page.locator('#reviewPanel').isVisible(),false);await page.locator('#focusBtn').click();
  // Minimum/maximum width at each breakpoint, including large text.
  for(const viewport of [1440,1100,900,650,375]){
   await page.setViewportSize({width:viewport,height:1000});
   for(const edge of ['Home','End']){
    await handle.focus();await page.keyboard.press(edge);
    if(process.env.BAUEN_SCREENSHOTS&&edge==='Home')await page.screenshot({path:path.join(process.env.BAUEN_SCREENSHOTS,`review-${viewport}-min.png`)});
    for(const large of [false,true]){
     await page.evaluate(large=>document.body.classList.toggle('large-type',large),large);
     const overflow=await page.evaluate(()=>[...document.querySelectorAll('#reviewPanel,#occurrencesPane,#batchActions,#batchActions button,#summary')].filter(e=>e.getClientRects().length&&e.scrollWidth>e.clientWidth+1).map(e=>e.id||e.tagName));
     assert.deepEqual(overflow,[],`overflow at ${viewport} / ${edge} / large=${large}`);
     const panel=await page.locator('#reviewPanel').boundingBox();assert.ok(panel.x>=64&&panel.x+panel.width<=viewport);
    }
   }
   await page.evaluate(()=>document.body.classList.remove('large-type'));
   if(process.env.BAUEN_SCREENSHOTS){await page.locator('#batchActions').scrollIntoViewIfNeeded();await page.screenshot({path:path.join(process.env.BAUEN_SCREENSHOTS,`review-${viewport}.png`)});}
  }
  // Dense pages must retain every pending marker, including beyond 1,500.
  await page.setViewportSize({width:1440,height:1000});
  await page.evaluate(()=>{
   state.page=0;state.selected.clear();$('search').value='';$('statusFilter').value='all';$('layerFilter').value='';
   state.marks=Array.from({length:1800},(_,i)=>({id:'dense'+i,page:0,category_id:'one',status:'pending',x:.1+(i%60)*.012,y:.1+Math.floor(i/60)*.02,attrs:{}}));
   fit();renderMarkers();
  });
  assert.equal(await page.locator('#markers g').count(),1800);
  assert.equal(await page.locator('#markers g[data-id="dense1799"] circle').getAttribute('stroke-dasharray'),'3 2');
  await page.evaluate(()=>{
   state.marks.push(...Array.from({length:2000},(_,i)=>({id:'confirmed'+i,page:0,category_id:'one',status:'confirmed',x:.5,y:.5,attrs:{}})));
   state.selected.add('confirmed1999');renderMarkers();
  });
  assert.equal(await page.locator('#markers g').count(),1801);
  assert.equal(await page.locator('#markers g').last().getAttribute('data-id'),'confirmed1999');
  assert.equal(await page.locator('#markerStatus').isVisible(),true);
  await page.evaluate(()=>{state.view={x:800,y:600,w:100,h:80};applyView();});
  await page.waitForFunction(()=>$('markers').children.length===0);
  assert.equal(await page.locator('#markerStatus').isVisible(),false);
  await page.evaluate(()=>{fit();$('showMarks').checked=false;renderMarkers();});
  assert.equal(await page.locator('#markers g').count(),0);
  assert.equal(await page.locator('#markerStatus').isVisible(),false);

  // Two middle clicks in a row fit the sheet; one alone, or two far apart, change nothing.
  await page.evaluate(()=>{
   fit();window.fitted=JSON.stringify(state.view);window.middle=[];state.view={x:800,y:600,w:100,h:80};applyView();
   addEventListener('mousedown',e=>{if(e.button===1)middle.push(e.defaultPrevented);});
  });
  const sheet=await page.locator('#viewer').boundingBox(),click=()=>page.mouse.click(sheet.x+sheet.width/2,sheet.y+sheet.height/2,{button:'middle'});
  const view=()=>page.evaluate(()=>state.view.w===100?'zoom':JSON.stringify(state.view)===fitted?'fit':'other');
  await click();assert.equal(await view(),'zoom');
  await page.waitForTimeout(450);await click();assert.equal(await view(),'zoom');
  await page.waitForTimeout(450);await click();await click();assert.equal(await view(),'fit');
  assert.deepEqual(await page.evaluate(()=>middle),[true,true,true,true],'the browser does not start its auto scroll');
  assert.match(await page.locator('#fitBtn').getAttribute('title'),/botão do meio/);

  // Long filenames in a short, narrow panel must keep the entire row readable.
  await page.setViewportSize({width:1280,height:680});
  await page.evaluate(()=>{
   document.documentElement.style.setProperty('--side','220px');
   document.body.classList.add('large-type');
   state.files=[state.file,...Array.from({length:12},(_,i)=>({
    ...state.file,id:'drawing-'+i,name:`BB-00300-SEL-PB-MAK-103-00-${i}-DETALHAMENTO.pdf`,
   }))];
   setSidebarCollapsed(false);renderFiles();
  });
  const files=page.locator('#files');
  assert.ok(await files.evaluate(e=>e.scrollHeight>e.clientHeight));
  const overflowingRows=await files.locator('.file').evaluateAll(rows=>rows.flatMap(row=>{
   const card=row.getBoundingClientRect(),info=row.querySelector('.file-info').getBoundingClientRect();
   return info.bottom>card.bottom+1||info.right>card.right+1
    ? [{name:row.textContent,card:card.toJSON(),info:info.toJSON()}] : [];
  }));
  assert.deepEqual(overflowingRows,[],'Filename and page count fit in every card');
  await files.hover();await page.mouse.wheel(0,250);
  await page.waitForFunction(()=>$('files').scrollTop>0);
  assert.equal(await page.evaluate(()=>state.file.id),'file');
  await page.keyboard.down('Shift');
  try{await page.mouse.wheel(0,120);}finally{await page.keyboard.up('Shift');}
  await page.waitForFunction(()=>state.file.id==='drawing-0'&&!state.busy);
  assert.equal(await files.locator('[aria-current=true]').getAttribute('data-file'),'drawing-0');
  assert.ok(await files.locator('[aria-current=true]').evaluate(row=>{
   const card=row.getBoundingClientRect(),list=$('files').getBoundingClientRect();
   return card.top>=list.top-1&&card.bottom<=list.bottom+1;
  }));

  assert.deepEqual(errors,[]);
  console.log('PASS: review actions, selection, keyboard, write queue, filters, markers, middle click, quantities table, resizing, responsive layouts, and wheel navigation in the file list.');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;}).finally(()=>server.close());
