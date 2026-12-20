// A manual point teaches its drawing: the user sees one short notice and the sample is saved.
// A second point on the same drawing, or a point on a wall, says nothing.
const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),net=require('node:net');
const {spawn}=require('node:child_process'),assert=require('node:assert/strict');
const {chromium}=require('playwright'),root=path.resolve(__dirname,'..');
const python=process.env.BAUEN_PYTHON||'python',tmp=fs.mkdtempSync(path.join(os.tmpdir(),'bauen-aprender-'));
const launcher=`
import sys
from pathlib import Path
sys.path[:0]=['.','tests']
import plantas
from test_survey import PONTOS
from bauen.app import create_app
from waitress import serve
out,port=Path(sys.argv[1]),int(sys.argv[2])
(out/'TER.pdf').write_bytes(plantas.planta(PONTOS+[('ponto',450,300),('ponto',650,300)]))
print('PRONTO',flush=True)
serve(create_app(out/'data'),host='127.0.0.1',port=port,threads=4)
`;
let server,browser;
async function main(){
 const socket=net.createServer();await new Promise(r=>socket.listen(0,'127.0.0.1',r));const port=socket.address().port;await new Promise(r=>socket.close(r));
 server=spawn(python,['-X','utf8','-u','-c',launcher,tmp,String(port)],{cwd:root,stdio:['ignore','pipe','pipe'],env:{...process.env,QTO_COFRE:'memoria'}});
 let logs='';server.stdout.on('data',d=>logs+=d);server.stderr.on('data',d=>logs+=d);
 const url='http://127.0.0.1:'+port,H={'X-Bauen-Client':'1','Content-Type':'application/json'};
 for(let i=0;i<300;i++){
  try{if((await fetch(url+'/api/v1/health')).ok)break;}catch{}
  if(server.exitCode!==null)throw Error(logs);
  await new Promise(r=>setTimeout(r,100));
 }
 const call=async(method,route,body)=>{const r=await fetch(url+'/api/v1'+route,{method,headers:H,...(body?{body:JSON.stringify(body)}:{})});assert.ok(r.ok,route+' '+r.status);return r.json();};
 const project=(await call('POST','/projects',{name:'Aprender'})).id;
 const form=new FormData();form.append('file',new Blob([fs.readFileSync(path.join(tmp,'TER.pdf'))]),'TER.pdf');
 await fetch(`${url}/api/v1/projects/${project}/files`,{method:'POST',headers:{'X-Bauen-Client':'1'},body:form});
 browser=await chromium.launch({headless:true,...(process.env.CHROMIUM_EXECUTABLE?{executablePath:process.env.CHROMIUM_EXECUTABLE,args:['--no-sandbox','--disable-dev-shm-usage','--no-zygote','--disable-gpu']}:{})});
 const p=await browser.newPage({viewport:{width:1440,height:1000}}),errors=[];await require('./browser_support')(p);
 p.on('pageerror',e=>errors.push(e.message));p.on('response',r=>{if(r.status()>=400)errors.push(r.status()+': '+r.url());});
 await p.goto(url);await p.waitForFunction(()=>window.Bauen&&state.file?.status==='ready'&&!state.busy);
 const learned=async()=>(await call('GET',`/projects/${project}/templates`)).filter(t=>t.origin==='marcacao');
 const point=async(x,y)=>{
  await p.evaluate(({x,y})=>{mode('count');$('category').value='SDAI-003';$('toast').textContent='';
   queueManualPoint({x:x/1190*state.baseW,y:y/842*state.baseH});},{x,y});
  await p.evaluate(()=>awaitManualWrites());
 };
 // The point on the round drawing: the drawing is saved and the user is told once.
 await point(450,300);
 await p.waitForFunction(()=>/Desenho novo guardado para Acionador manual/.test($('toast').textContent));
 assert.equal((await learned()).length,1);
 // The same drawing again and a wall: nothing is saved, nothing is said.
 await point(650,300);await point(80,300);
 await p.waitForTimeout(2500);
 assert.equal(await p.evaluate(()=>$('toast').textContent),'');
 assert.equal((await learned()).length,1);
 // Meus símbolos says where the sample came from.
 await p.evaluate(()=>$('symbolsBtn').click());await p.waitForFunction(()=>$('dialog').open);
 assert.match(await p.evaluate(()=>$('dialogContent').innerText),/aprendido da sua marcação/);
 await p.evaluate(()=>$('dialog').close());
 // Cadastrar equipamento: the symbol is picked with a click on the plant and comes back as a crop.
 const onPlant=(x,y)=>p.evaluate(({x,y})=>{const m=$('plan').getScreenCTM(),q=$('plan').createSVGPoint();q.x=x/1190*state.baseW;q.y=y/842*state.baseH;const s=q.matrixTransform(m);return {x:s.x,y:s.y};},{x,y});
 await p.evaluate(()=>$('newCategory').click());await p.waitForFunction(()=>$('dialog').open&&$('newSymbol'));
 await p.locator('#newName').fill('Sensor de teste');await p.locator('#newSymbol').click();
 await p.waitForFunction(()=>!$('dialog').open&&state.mode==='symbol');
 await p.keyboard.press('Escape');await p.waitForFunction(()=>$('dialog').open&&state.mode==='pan');
 assert.equal(await p.locator('#newName').inputValue(),'Sensor de teste','Esc brings the dialog back as it was');
 await p.locator('#newSymbol').click();await p.waitForFunction(()=>!$('dialog').open);
 const at=await onPlant(152,151);await p.mouse.click(at.x,at.y);
 await p.waitForFunction(()=>$('dialog').open&&document.querySelector('.symbol-pick img'));
 assert.equal(await p.locator('#newName').inputValue(),'Sensor de teste');
 assert.equal(await p.locator('.symbol-pick img').evaluate(img=>new Promise(r=>img.complete?r(img.naturalWidth>0):img.onload=()=>r(true))),true);
 await p.locator('#dialogSubmit').click();await p.waitForFunction(()=>!$('dialog').open);
 await p.waitForFunction(()=>/cadastrado com o símbolo/.test($('toast').textContent));
 const added=await p.evaluate(()=>state.catalog.find(c=>c.name==='Sensor de teste').id);
 assert.equal(await p.evaluate(()=>$('category').value),added);
 assert.deepEqual((await call('GET',`/projects/${project}/templates`)).filter(t=>t.category_id===added).map(t=>t.origin),['amostra']);
 // A name like one in the catalog asks first; the same device registered twice is joined into the other.
 await p.evaluate(()=>$('newCategory').click());await p.waitForFunction(()=>$('dialog').open&&$('newName'));
 await p.locator('#newName').fill('SENSOR TESTE');await p.locator('#dialogSubmit').click();
 await p.waitForFunction(()=>!$('newAnywayLine').hidden);assert.match(await p.evaluate(()=>$('toast').textContent),/Já existe "Sensor de teste"/);
 await p.evaluate(()=>$('dialog').close());errors.splice(errors.findIndex(e=>/^409: .*\/catalog$/.test(e)),1);   // That refusal was expected.
 await p.evaluate(()=>$('mergeCategory').click());await p.waitForFunction(()=>$('dialog').open&&$('mergeFrom'));
 assert.equal(await p.locator('#mergeFrom').inputValue(),added);await p.locator('#mergeInto').selectOption('SDAI-003');
 assert.match(await p.evaluate(()=>$('mergeNote').textContent),/de Sensor de teste passam para Acionador manual/);
 await p.locator('#dialogSubmit').click();await p.waitForFunction(()=>!$('dialog').open);
 assert.match(await p.evaluate(()=>$('toast').textContent),/Sensor de teste juntado em Acionador manual/);
 assert.equal(await p.evaluate(()=>state.catalog.some(c=>c.name==='Sensor de teste')),false);
 assert.equal(await p.evaluate(()=>$('category').value),'SDAI-003');
 // Limpar levantamento da planta, in the menu beside the survey button: asks, then the count is zero.
 await p.locator('#surveyMenuBtn').click();await p.waitForFunction(()=>$('surveyMenu').matches(':popover-open'));
 await p.locator('#clearPlantBtn').click();await p.waitForFunction(()=>$('dialog').open);
 assert.equal(await p.evaluate(()=>$('dialogTitle').textContent),'Limpar levantamento da planta');
 assert.match(await p.evaluate(()=>$('dialogContent').innerText),/Saem 3 pontos de TER\.pdf: todos marcados à mão\. A contagem da planta volta a zero.*Meus símbolos/s);
 await p.locator('#dialogSubmit').click();await p.waitForFunction(()=>!$('dialog').open);
 assert.match(await p.evaluate(()=>$('toast').textContent),/Planta limpa: 3 pontos saíram/);
 assert.equal(await p.evaluate(()=>state.marks.length),0);
 assert.equal((await call('GET',`/files/${(await p.evaluate(()=>state.file.id))}/marks`)).length,0);
 assert.equal((await learned()).length,1);
 assert.deepEqual(errors,[]);
 console.log('PASS manual point teaches its drawing; new equipment with its symbol picked on the plant, similar name asked, repeated one joined; plant cleared from the survey menu');
}
main().catch(e=>{console.error(e);process.exitCode=1;}).finally(async()=>{await browser?.close();server?.kill();fs.rmSync(tmp,{recursive:true,force:true});});
