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
const patches=[];
const server=http.createServer(async(req,res)=>{
 const url=new URL(req.url,'http://localhost'),p=url.pathname;
 const json=data=>{res.setHeader('Content-Type','application/json');res.end(JSON.stringify(data));};
 if(p==='/api/v1/projects')return json([{id:'project',name:'Projeto de teste'}]);
 if(p==='/api/v1/catalog')return json(catalog);
 if(p==='/api/v1/projects/project/files')return json([file]);
 if(p==='/api/v1/files/file/marks')return json(marks);
 if(p==='/api/v1/files/file/zones')return json([]);
 if(/^\/api\/v1\/files\/drawing-\d+\/(marks|zones)$/.test(p))return json([]);
 if(p==='/api/v1/projects/project/quantities')return json({items:catalog.map(c=>({...c,confirmed:marks.filter(m=>m.category_id===c.id&&m.status==='confirmed').length,pending:marks.filter(m=>m.category_id===c.id&&m.status==='pending').length})),out_of_scope:3});
 if(p==='/api/v1/marks'&&req.method==='PATCH'){
  let raw='';for await(const part of req)raw+=part;const body=JSON.parse(raw);patches.push(body);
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
  await page.goto(`http://127.0.0.1:${server.address().port}`);await page.waitForFunction(()=>document.querySelectorAll('[data-check]').length===200);
  // Quantities: the only discipline is the header; equipment and project total agree.
  assert.deepEqual(await page.locator('#summary tr').evaluateAll(rows=>rows.map(row=>[...row.cells].map(cell=>cell.textContent))),[
   ['SDAI','Conf.','Pend.'],[catalog[0].name,'0','205'],['Total do projeto','0','205'],
  ]);
  assert.match(await page.locator('#summary').textContent(),/3 marcações de outras disciplinas continuam guardadas/);
  await page.locator('#occurrencesTab').click();
  assert.equal(await page.locator('#batchActions').isVisible(),false);
  await page.locator('[data-check="m0"]').check();
  assert.equal(await page.locator('#batchActions button').count(),6);
  assert.equal(await page.locator('#batchActions').isVisible(),true);
  assert.equal(await page.evaluate(()=>document.activeElement.dataset.check),'m0');
  assert.equal(await page.evaluate(()=>$('batchActions').closest('tr').previousElementSibling.querySelector('input').dataset.check),'m0');
  await page.locator('[data-check="m1"]').check();
  assert.equal(await page.locator('#selectionCount').textContent(),'2 equipamentos selecionados');
  assert.equal(await page.evaluate(()=>$('batchActions').closest('tr').previousElementSibling.querySelector('input').dataset.check),'m1');
  await page.evaluate(()=>renderCatalog('two'));
  async function action(id,updates,dialog){
   const n=patches.length;await page.locator('#'+id).click();
   if(dialog){if(id==='noteBtn')await page.locator('#noteText').fill('Revisado em conjunto');await page.locator('#dialogSubmit').click();}
   await page.waitForFunction(()=>$('saveStatus').textContent==='Tudo salvo'&&$('busy').hidden&&!$('dialog').open);
   assert.equal(patches.length,n+1);assert.deepEqual(patches.at(-1).updates,updates);
   assert.deepEqual(patches.at(-1).changes.map(m=>m.id),['m0','m1']);
  }
  await action('classifyBtn',{category_id:'two'});
  await page.locator('#confirmBtn').click();assert.equal(patches.length,1);await page.locator('#cancelDialog').click();
  await action('confirmBtn',{status:'confirmed'},true);
  await action('rejectBtn',{status:'rejected'});
  await action('pendingBtn',{status:'pending'});
  await action('noteBtn',{note:'Revisado em conjunto'},true);
  await page.locator('[data-check="m1"]').uncheck();
  assert.equal(await page.evaluate(()=>$('batchActions').closest('tr').previousElementSibling.querySelector('input').dataset.check),'m0');
  await page.locator('[data-check="m0"]').uncheck();assert.equal(await page.locator('#batchActions').isVisible(),false);
  await page.locator('#selectAll').check();assert.equal(await page.locator('#selectionCount').textContent(),'205 equipamentos selecionados');
  assert.equal(await page.evaluate(()=>$('batchActions').closest('tr').previousElementSibling.querySelector('input').dataset.check),'m0');
  await page.locator('#rejectBtn').click();await page.waitForFunction(()=>!state.busy);assert.equal(patches.at(-1).changes.length,205);
  await page.locator('#clearBtn').click();assert.equal(await page.locator('#batchActions').isVisible(),false);
  await page.locator('#statusFilter').selectOption('rejected');await page.locator('[data-check="m0"]').check();
  await page.locator('#pendingBtn').click();await page.waitForFunction(()=>!state.busy);
  assert.equal(await page.locator('[data-check="m0"]').count(),0);assert.equal(await page.locator('#batchActions').isVisible(),true);
  await page.locator('#clearBtn').click();
  await page.locator('#statusFilter').selectOption('all');
  await page.evaluate(()=>{state.selected=new Set(['m204']);renderRows();});
  assert.equal(await page.locator('[data-check="m204"]').count(),1);assert.equal(await page.locator('#batchActions').isVisible(),true);
  await page.locator('#search').fill('Equipamento 1');assert.equal(await page.locator('#batchActions').isVisible(),false);
  await page.locator('#search').fill('');
  await page.locator('[data-check="m0"]').check();
  await page.locator('#pageSelect').selectOption('1');assert.equal(await page.locator('#batchActions').isVisible(),false);
  await page.locator('#pageSelect').selectOption('0');await page.locator('[data-check="m0"]').check();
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
  await page.locator('#occurrencesTab').click();await page.locator('[data-check="m0"]').check();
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
  const list=page.locator('#files');
  assert.ok(await list.evaluate(e=>e.scrollHeight>e.clientHeight));
  const overflowingRows=await list.locator('.file').evaluateAll(rows=>rows.flatMap(row=>{
   const card=row.getBoundingClientRect(),info=row.querySelector('.file-info').getBoundingClientRect();
   return info.bottom>card.bottom+1||info.right>card.right+1
    ? [{name:row.textContent,card:card.toJSON(),info:info.toJSON()}] : [];
  }));
  assert.deepEqual(overflowingRows,[],'Filename and page count fit in every card');
  await list.hover();await page.mouse.wheel(0,250);
  await page.waitForFunction(()=>$('files').scrollTop>0);
  assert.equal(await page.evaluate(()=>state.file.id),'file');
  await page.keyboard.down('Shift');
  try{await page.mouse.wheel(0,120);}finally{await page.keyboard.up('Shift');}
  await page.waitForFunction(()=>state.file.id==='drawing-0'&&!state.busy);
  assert.equal(await list.locator('[aria-current=true]').getAttribute('data-file'),'drawing-0');
  assert.ok(await list.locator('[aria-current=true]').evaluate(row=>{
   const card=row.getBoundingClientRect(),list=row.parentElement.getBoundingClientRect();
   return card.top>=list.top-1&&card.bottom<=list.bottom+1;
  }));

  assert.deepEqual(errors,[]);
  console.log('PASS: review actions, selection, filters, markers, quantities table, resizing, responsive layouts, and wheel navigation in the file list.');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;}).finally(()=>server.close());
