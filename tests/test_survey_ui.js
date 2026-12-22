// Automatic survey on the shipped UI + real server: start, follow, review, history and undo.
const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),net=require('node:net');
const {spawn,spawnSync}=require('node:child_process'),assert=require('node:assert/strict');
const {chromium}=require('playwright'),root=path.resolve(__dirname,'..');
const python=process.env.BAUEN_PYTHON||'python',tmp=fs.mkdtempSync(path.join(os.tmpdir(),'bauen-survey-'));
const plans=`
import sys
from pathlib import Path
sys.path.insert(0,'tests')
import plantas
out=Path(sys.argv[1])
(out/'SDAI-EX-1005-TER-R00.pdf').write_bytes(plantas.planta([('detector',150,150),('detector',350,150),('detector',550,150),('acionador',150,560),('avisador',200,560),('acionador',820,600)]))
(out/'SDAI-EX-1006-PV1-R00.dxf').write_bytes(plantas.desenho([('DETECTOR_DE_FUMACA',20,20),('DETECTOR_DE_FUMACA',60,20),('DET_FUM',100,20),('XPTO',100,60)],{'DETECTOR_DE_FUMACA':'circulo','DET_FUM':'circulo','XPTO':'triangulo'}))
`;
let server,browser;
async function main(){
 const made=spawnSync(python,['-X','utf8','-c',plans,tmp],{cwd:root,encoding:'utf8'});assert.equal(made.status,0,made.stderr);
 const socket=net.createServer();await new Promise(r=>socket.listen(0,'127.0.0.1',r));const port=socket.address().port;await new Promise(r=>socket.close(r));
 server=spawn(python,['-u','run.py','--no-browser','--port',String(port),'--data-dir',path.join(tmp,'data')],{cwd:root,stdio:['ignore','pipe','pipe'],env:{...process.env,QTO_COFRE:'memoria'}});
 let logs='';server.stdout.on('data',d=>logs+=d);server.stderr.on('data',d=>logs+=d);
 const url='http://127.0.0.1:'+port,H={'X-Bauen-Client':'1','Content-Type':'application/json'};
 for(let i=0;i<100;i++){
  try{if((await fetch(url+'/api/v1/health')).ok)break;}catch{}
  if(server.exitCode!==null)throw Error(logs);
  await new Promise(r=>setTimeout(r,100));
 }
 const call=async(method,route,body)=>{const r=await fetch(url+'/api/v1'+route,{method,headers:H,...(body?{body:JSON.stringify(body)}:{})});assert.ok(r.ok,route+' '+r.status);return r.json();};
 const project=(await call('POST','/projects',{name:'Levantamento'})).id,files=[];
 for(const name of ['SDAI-EX-1005-TER-R00.pdf','SDAI-EX-1006-PV1-R00.dxf']){
  const form=new FormData();form.append('file',new Blob([fs.readFileSync(path.join(tmp,name))]),name);
  files.push((await (await fetch(`${url}/api/v1/projects/${project}/files`,{method:'POST',headers:{'X-Bauen-Client':'1'},body:form})).json()).id);
 }
 // Placed by hand over a detector: what the counter finds there has to be rejected.
 const size=(await call('GET',`/projects/${project}/files`))[0].metadata.pages[0];
 const manual=await call('POST',`/files/${files[0]}/marks`,{page:0,x:350/size.width,y:150/size.height,category_id:'SDAI-004',status:'confirmed'});
 browser=await chromium.launch({headless:true,...(process.env.CHROMIUM_EXECUTABLE?{executablePath:process.env.CHROMIUM_EXECUTABLE,args:['--no-sandbox','--disable-dev-shm-usage','--no-zygote','--disable-gpu']}: {})});
 const p=await browser.newPage({viewport:{width:1440,height:1000}}),errors=[];await require('./browser_support')(p);
 p.on('pageerror',e=>errors.push(e.message));p.on('response',r=>{if(r.status()>=400)errors.push(r.status()+': '+r.url());});
 const ready=()=>p.waitForFunction(()=>window.Bauen&&state.file?.status==='ready'&&!state.busy),text=id=>p.evaluate(id=>$(id).innerText.replace(/\s+/g,' ').trim(),id);
 const ended=()=>p.waitForFunction(()=>!$('surveyPanel').hidden&&$('surveyCancel').hidden&&!state.busy&&$('saveStatus').textContent==='Tudo salvo');
 const opened=()=>p.waitForFunction(()=>$('dialog').open&&!state.busy),closed=()=>p.waitForFunction(()=>!$('dialog').open&&!state.busy);
 const rows=()=>p.evaluate(()=>[...document.querySelectorAll('#rows tr')].map(tr=>({name:tr.cells[0].textContent,state:tr.cells[1].textContent.trim(),origin:tr.cells[3].querySelector('.badge').textContent,details:tr.cells[3].textContent})));
 const filter=async value=>{await p.locator('#statusFilter').selectOption(value);await p.waitForTimeout(80);return rows();};
 await p.goto(url);await ready();

 // One button starts it: the whole project, with the threshold of the project; the Inspector and the legend reader use the free server AI.
 await p.locator('#surveyBtn').click();await opened();
 assert.deepEqual(await p.locator('#surveyScope option').allTextContents(),['Planta aberta: SDAI-EX-1005-TER-R00.pdf','Pavimento: Térreo (1 página)','Pavimento: Pavimento 1 (1 página)','Projeto inteiro (2 páginas)']);
 assert.equal(await text('surveyThreshold'),'90%');assert.equal(await p.locator('[data-stage=validador]').inputValue(),'servidor');
 assert.equal(await p.locator('#surveyAgent').isVisible(),false);
 // Only free choices, no money anywhere: the paid agent is not offered and there is no cost field.
 await p.locator('.advanced-settings summary').click();
 assert.deepEqual(await p.locator('[data-stage=validador] option').allTextContents(),['Regras','Agente de IA (servidor)','IA simulada (teste)']);
 assert.deepEqual(await p.locator('[data-stage=leitor] option').allTextContents(),['Regras','Agente de IA (servidor)','IA simulada (teste)']);assert.equal(await p.locator('[data-stage=leitor]').inputValue(),'servidor');
 assert.match(await text('surveyAgent'),/servidor BAUEN recebe recortes.*Gemini, do Google, no plano gratuito.*Google pode usar/);
 assert.match(await text('surveyAgent'),/IA não ativada.*botão BQ.*IA e ativação/);
 // The simulated AI tests the flow offline: it says so and needs no activation.
 await p.locator('[data-stage=validador]').selectOption('simulada');await p.locator('[data-stage=leitor]').selectOption('simulada');
 assert.match(await text('surveyAgent'),/IA simulada serve para testar o fluxo: não usa a internet.*não olha o desenho/);assert.doesNotMatch(await text('surveyAgent'),/IA não ativada/);
 await p.locator('[data-stage=validador]').selectOption('servidor');await p.locator('[data-stage=leitor]').selectOption('servidor');
 assert.doesNotMatch(await text('dialogContent'),/US\$|custo|pago/i);assert.equal(await p.locator('#surveyCost').count(),0);
 // A bad value in the closed section opens it.
 await p.locator('#surveySeconds').fill('5');await p.locator('.advanced-settings summary').click();await p.locator('#dialogSubmit').click();
 assert.equal(await p.locator('#surveySeconds').isVisible(),true);assert.equal(await p.evaluate(()=>$('dialog').open),true);
 await p.locator('#surveySeconds').fill('120');
 await p.locator('[data-stage=validador]').selectOption('regras');await p.locator('[data-stage=leitor]').selectOption('regras');await p.locator('#surveyScope').selectOption({label:'Projeto inteiro (2 páginas)'});
 await p.locator('#dialogSubmit').click();await p.waitForFunction(()=>!$('surveyPanel').hidden);
 assert.equal(await p.evaluate(()=>state.busy),false); // The screen stays free while it runs.
 await ended();
 assert.deepEqual(await p.locator('#surveySteps b').allTextContents(),['Contador','Inspetor','Aprovador']);
 assert.deepEqual(await p.locator('#surveySteps li').evaluateAll(l=>l.map(e=>[e.dataset.state,e.querySelector('progress').value])),[['feito',100],['feito',100],['feito',100]]);
 assert.match(await p.locator('[data-step=validador]').getAttribute('title'),/^Inspetor · por regras\n7 válidos · 1 suspeito · 1 rejeitado$/);
 assert.equal(await text('surveyTitle'),'Levantamento concluído · Projeto inteiro');assert.equal(await text('surveyStage'),'2 ocorrências esperam a sua revisão.');
 assert.deepEqual(await p.locator('#surveySteps li').evaluateAll(l=>l.map(e=>e.title.split('\n')[1])),['9 candidatos','7 válidos · 1 suspeito · 1 rejeitado','6 confirmados · 2 pendentes · 1 excluído']);   // Os números ficam na dica e no resumo.
 // The open plant and the totals are already up to date: manual point, 4 confirmed here and 2 in the DXF.
 assert.equal(await text('confirmedCount'),'7');assert.equal(await p.evaluate(()=>state.marks.length),7);

 // Summary by floor; "Revisar" opens the queue with the reason of each one.
 await p.locator('#surveyResult').click();await opened();
 assert.deepEqual(await p.locator('.survey-table').first().locator('tbody tr,tfoot tr').evaluateAll(trs=>trs.map(tr=>[...tr.cells].map(c=>c.textContent))),
  [['Térreo','4','1','1','0','Primeiro levantamento'],['Pavimento 1','2','1','0','0','Primeiro levantamento'],['Total','6','2','1','0','']]);
 assert.match(await text('dialogContent'),/Blocos sem equipamento SDAI-EX-1006-PV1-R00\.dxf: XPTO \(1\)/);
 await p.locator('#dialogSubmit').click();await closed();await p.waitForFunction(()=>$('queueNext').offsetParent);
 let list=await rows();
 assert.equal(list.length,1);assert.equal(list[0].state,'Pendente');assert.equal(list[0].origin,'Automático');assert.match(list[0].details,/Não há avisador a até 5 metros deste acionador/);
 assert.match(await text('queueText'),/Mais 2 em 1 outra planta/);   // The suspect one and the DXF block without equipment.assert.equal(await p.evaluate(()=>state.selected.size),1);
 // What is suspect never enters "confirm all above".
 assert.equal(await p.locator('#confidenceBar').isVisible(),false);
 // The person decides: C confirms, the list ends and the next plant is one click away.
 await p.keyboard.press('c');await p.waitForFunction(()=>$('saveStatus').textContent==='Tudo salvo'&&!document.querySelector('#rows tr'));
 assert.equal(await text('tableEmpty'),'Nada pendente nesta planta.');
 await p.locator('#queueNext').click();await p.waitForFunction(id=>state.file.id===id&&!state.busy&&document.querySelector('#rows tr'),files[1]);
 list=await rows();assert.equal(list.length,2);assert.match(list[0].details,/DET_FUM.*Confiança de 78%, abaixo do limiar de 90%/);assert.equal(list[1].name,'Classificar equipamento');
 await p.waitForFunction(()=>$('queueNext').hidden);assert.match(await text('queueText'),/Não há mais em outras plantas/);

 // What the survey left out is listed in Excluídos, not in Todos; every occurrence says where it came from.
 await p.evaluate(id=>Bauen.openSheet(id),files[0]);await p.waitForFunction(id=>state.file.id===id&&!state.busy,files[0]);
 list=await filter('rejected');assert.equal(list.length,1);assert.equal(list[0].state,'Excluído');assert.match(list[0].details,/Está em cima de Avisador sonoro e visual, que você já confirmou/);
 list=await filter('all');assert.equal(list.length,6);assert.ok(!list.some(r=>r.state==='Excluído'));assert.match(await text('tableFoot'),/1 excluída pelo levantamento à parte, no filtro Excluídos/);
 assert.deepEqual(list.map(r=>r.origin).sort(),[...Array(5).fill('Automático'),'Manual']);
 await p.evaluate(()=>{const m=state.marks.find(m=>m.attrs.survey?.acao==='confirmar');m.attrs.survey.origem='agente claude';Bauen.renderRows();});
 assert.equal((await rows()).filter(r=>r.origin==='Validado por IA').length,1);

 // History: who, when and why, with each occurrence of the survey on request.
 await p.evaluate(()=>$('historyBtn').click());await opened();
 const saved=p.locator('.audit-line',{hasText:'Levantamento: resultado gravado'});await saved.locator('summary').click();
 assert.match(await saved.innerText(),/Aprovador \(regras\)[\s\S]*Confirma o que é válido e tem 90% ou mais de confiança/);
 await saved.locator('[data-run] button').click();await saved.locator('li').first().waitFor();assert.equal(await saved.locator('li').count(),9);
 await p.locator('#cancelDialog').click();

 // After a reload the page finds the survey again, running or finished. The server answers "running" for a while here.
 const id=await p.evaluate(()=>localStorage.getItem('bauen-q-survey')),real=await call('GET','/surveys/'+id);
 const busy={...real,estado:'running',resumo:null,andamento:{...real.andamento,rotulo:'Conferindo cada achado…',etapa:'validador',etapas:{...real.andamento.etapas,validador:{...real.andamento.etapas.validador,estado:'andamento',progresso:40,pedida:'simulada',implementacao:'simulada'}}}};
 let asked=0,cancelled=0;
 await p.route('**/api/v1/projects/*/surveys',route=>route.fulfill({json:{ativo:busy,anteriores:[]}}),{times:1});
 await p.route('**/api/v1/surveys/'+id,route=>{if(route.request().method()==='DELETE'){cancelled++;return route.fulfill({json:busy});}return ++asked<3?route.fulfill({json:busy}):route.continue();});
 await p.reload();await ready();await p.waitForFunction(()=>!$('surveyPanel').hidden);
 assert.equal(await text('surveyTitle'),'Levantamento automático · Projeto inteiro');assert.equal(await text('surveyStage'),'IA simulada Conferindo cada achado…');assert.equal(await p.locator('#surveyStage .badge.warning').count(),1);
 assert.equal(await p.locator('[data-step=validador] progress').getAttribute('value'),'40');
 await p.locator('#surveyCancel').click();await ended();assert.equal(cancelled,1);assert.ok(asked>=3);
 assert.match(await text('surveyTitle'),/^Levantamento concluído/);assert.equal(await p.locator('#surveyStage .badge').count(),0);   // The real one was by rules.
 await p.unroute('**/api/v1/surveys/'+id);
 // One that stopped halfway offers to go on, until the person closes it.
 const halted={...real,id:'parado',estado:'interrupted',resumo:null};let resumed=0;
 await p.route('**/api/v1/projects/*/surveys',route=>route.fulfill({json:{ativo:null,anteriores:[halted]}}));
 await p.route('**/api/v1/surveys/parado*',route=>route.fulfill({json:halted}));
 await p.route('**/api/v1/surveys/parado/resume',route=>{resumed++;return route.fulfill({status:202,json:halted});});
 await p.reload();await ready();await p.waitForFunction(()=>!$('surveyPanel').hidden);
 assert.match(await text('surveyPanel'),/^Levantamento interrompido.*Nada mudou no levantamento/);
 await p.locator('#surveyAgain').click();await p.waitForTimeout(200);assert.equal(resumed,1);assert.equal(await text('surveyAgain'),'Continuar');
 await p.locator('#surveyClose').click();await p.reload();await ready();await p.waitForTimeout(300);assert.equal(await p.locator('#surveyPanel').isVisible(),false);
 await p.unroute('**/api/v1/projects/*/surveys');

 // Undoing takes the whole survey back and keeps what the person decided.
 await p.locator('#surveyBtn').click();await opened();await p.locator('#dialogContent details').last().locator('summary').click();
 await p.locator('[data-survey="0"]').click();await p.locator('#surveyUndo').waitFor();await p.locator('#surveyUndo').click();
 assert.match(await text('dialogContent'),/Manter 1 ocorrência que você já revisou/);
 await p.locator('#dialogSubmit').click();await closed();await p.waitForFunction(()=>/Levantamento desfeito/.test($('toast').textContent));
 const left=await call('GET',`/files/${files[0]}/marks`);
 assert.equal(left.length,2);assert.ok(left.some(m=>m.id===manual.id));assert.equal(await p.evaluate(()=>state.marks.length),2);
 assert.deepEqual((await call('GET',`/files/${files[1]}/marks`)).map(m=>m.status),['pending','pending','pending','pending']);
 assert.deepEqual(errors,[]);
 console.log('PASS survey: start, stages, summary, review queue, rejected, origin, history, reload, resume and undo.');
}
main().catch(error=>{console.error(error);process.exitCode=1;}).finally(async()=>{await browser?.close();server?.kill();await new Promise(r=>setTimeout(r,400));try{fs.rmSync(tmp,{recursive:true,force:true});}catch{}process.exit();});
