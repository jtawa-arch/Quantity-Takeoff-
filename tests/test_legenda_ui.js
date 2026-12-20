// Legend approval on the shipped UI: the AI proposes, nothing is used until the user approves.
// The server runs with a fake `ia` function and a token in memory: nothing leaves this computer.
const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),net=require('node:net');
const {spawn}=require('node:child_process'),assert=require('node:assert/strict');
const {chromium}=require('playwright'),root=path.resolve(__dirname,'..');
const python=process.env.BAUEN_PYTHON||'python',tmp=fs.mkdtempSync(path.join(os.tmpdir(),'bauen-legenda-'));
const launcher=`
import sys
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=['.','tests']
import plantas
from test_survey import PONTOS
from bauen import servidor
from bauen.app import create_app
from waitress import serve
out,port=Path(sys.argv[1]),int(sys.argv[2])
with patch.dict(plantas.NOMES,detector='SENSOR PONTUAL TIPO S1',central='PAINEL CONTROLE',avisador='DETECTOR MULTICRITÉRIO INSTALADO NA LAJE EM CAIXA'):
    (out/'SDAI-EX-1005-TER-R00.pdf').write_bytes(plantas.planta(PONTOS))
def ia(corpo,segundos):
    respostas={'SENSOR':('SDAI-001',93,'Círculo com o texto sensor: detector de fumaça.'),'PAINEL':('SDAI-005',62,'Painel de controle, talvez a central.')}
    itens=[]
    for n,item in enumerate(corpo['itens'],1):
        eq,conf,motivo=next((v for k,v in respostas.items() if k in item['texto']),('nenhum',90,'Não é do catálogo.'))
        itens.append(dict(item=n,equipamento=eq,confianca=conf,motivo=motivo))
    return dict(ok=True,etapa='legenda',itens=itens,aviso=None,uso=dict(modelo='falso',custo_usd=0),situacao={})
cofre=servidor.CofreMemoria();cofre.gravar(dict(token='qto_'+'a'*43,nome='PC-TESTE'))
servidor._cofre=cofre;servidor.ia=ia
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
 const project=(await call('POST','/projects',{name:'Legenda'})).id,name='SDAI-EX-1005-TER-R00.pdf';
 const form=new FormData();form.append('file',new Blob([fs.readFileSync(path.join(tmp,name))]),name);
 const file=(await (await fetch(`${url}/api/v1/projects/${project}/files`,{method:'POST',headers:{'X-Bauen-Client':'1'},body:form})).json()).id;
 await call('PATCH',`/projects/${project}/settings`,{leitor:'servidor'});
 browser=await chromium.launch({headless:true,...(process.env.CHROMIUM_EXECUTABLE?{executablePath:process.env.CHROMIUM_EXECUTABLE,args:['--no-sandbox','--disable-dev-shm-usage','--no-zygote','--disable-gpu']}:{})});
 const p=await browser.newPage({viewport:{width:1440,height:1000}}),errors=[];await require('./browser_support')(p);
 p.on('pageerror',e=>errors.push(e.message));p.on('response',r=>{if(r.status()>=400)errors.push(r.status()+': '+r.url());});
 const ready=()=>p.waitForFunction(()=>window.Bauen&&state.file?.status==='ready'&&!state.busy),text=id=>p.evaluate(id=>$(id).innerText.replace(/\s+/g,' ').trim(),id);
 const ended=()=>p.waitForFunction(()=>!$('surveyPanel').hidden&&$('surveyCancel').hidden&&!state.busy&&$('saveStatus').textContent==='Tudo salvo');
 const opened=()=>p.waitForFunction(()=>$('dialog').open&&!state.busy);
 const approval=()=>p.waitForFunction(()=>$('dialog').open&&$('dialogTitle').textContent==='Aprovar a legenda');
 const confirmed=async()=>(await call('GET',`/files/${file}/marks`)).filter(m=>m.status==='confirmed').map(m=>m.category_id).sort();
 await p.goto(url);await ready();

 // First survey: the AI proposes two lines, nothing of it is used.
 await p.locator('#surveyBtn').click();await opened();
 assert.equal(await p.locator('[data-stage=leitor]').inputValue(),'servidor');
 assert.match(await p.locator('#surveyAgent').textContent(),/espera a sua aprovação/);
 await p.locator('#dialogSubmit').click();await ended();
 assert.doesNotMatch(await text('surveyStage'),/legenda/);   // O botão Aprovar legenda já diz isso.
 assert.equal(await p.locator('#surveyLegend').innerText(),'Aprovar legenda (2)');
 const before=await confirmed();assert.ok(!before.includes('SDAI-001')&&!before.includes('SDAI-005'),before.join());

 // The summary says it and opens the same approval.
 await p.locator('#surveyResult').click();await opened();
 assert.match(await text('dialogContent'),/A IA propôs o equipamento de 2 linhas da legenda.*Nada foi usado ainda/);
 await p.locator('#surveyLegendOpen').click();await approval();
 const lines=p.locator('.legend-lines').first().locator('.legend-line');
 assert.equal(await lines.count(),2);
 // The confident one comes chosen; the doubtful one waits. Each shows the symbol cut from the plant.
 const sensor=lines.filter({hasText:'SENSOR PONTUAL TIPO S1'}),painel=lines.filter({hasText:'PAINEL CONTROLE'});
 assert.match(await sensor.innerText(),/IA: Detector de fumaça.*\(93%\)/);
 assert.equal(await sensor.locator('select').inputValue(),'SDAI-001');
 assert.equal(await painel.locator('select').inputValue(),'');
 await p.waitForFunction(()=>[...document.querySelector('.legend-lines').querySelectorAll('.legend-symbol')].every(i=>i.complete&&i.naturalWidth>0));
 // The user accepts the central too, and runs again.
 await painel.locator('select').selectOption('SDAI-005');
 // A line the AI did not know: the user adds the device to the catalog, by its name only.
 await p.locator('details:has-text("A IA não reconheceu")').evaluate(d=>d.open=true);
 const multi=p.locator('.legend-line',{hasText:'MULTICRITÉRIO'});
 assert.equal(await multi.locator('b').innerText(),'DETECTOR MULTICRITÉRIO');
 assert.equal(await multi.locator('.legend-new').isHidden(),true);
 await multi.locator('select').selectOption('novo');
 assert.equal(await multi.locator('.legend-new').isVisible(),true);
 assert.equal(await multi.locator('.legend-new').inputValue(),'Detector multicritério');
 assert.equal(await p.locator('#legendRerun').isChecked(),true);
 const first=await p.evaluate(()=>localStorage.getItem('bauen-q-survey'));
 await p.locator('#dialogSubmit').click();
 await p.waitForFunction(first=>{const now=localStorage.getItem('bauen-q-survey');return now&&now!==first;},first);
 await ended();
 assert.equal(await p.locator('#surveyLegend').isHidden(),true);
 const created=(await call('GET','/catalog')).find(c=>c.name==='Detector multicritério');
 assert.ok(created&&created.id.startsWith('CUSTOM-'));
 assert.ok(await p.evaluate(id=>state.catalog.some(c=>c.id===id),created.id));
 const after=await confirmed();
 assert.equal(after.filter(c=>c==='SDAI-001').length,4,after.join());assert.ok(after.includes('SDAI-005'),after.join());assert.ok(after.includes(created.id),after.join());
 const decided=await call('GET',`/projects/${project}/legend-links`);
 assert.deepEqual(decided.map(d=>[d.texto,d.equipamento]).sort(),[['DETECTOR MULTICRITÉRIO INSTALADO NA LAJE EM CAIXA',created.id],['PAINEL CONTROLE','SDAI-005'],['SENSOR PONTUAL TIPO S1','SDAI-001']]);

 // Later the user changes their mind: the decided lines are listed, and one is refused.
 await p.locator('#surveyResult').click();await opened();
 assert.match(await text('dialogContent'),/2 linhas da legenda que você aprovou foram usadas/);
 await p.locator('#surveyLegendOpen').click();await approval();
 await p.locator('details:has-text("Decididas antes")').evaluate(d=>d.open=true);
 await p.locator('.legend-line',{hasText:'PAINEL CONTROLE'}).locator('select').selectOption('nao');
 await p.locator('#legendRerun').uncheck();
 await p.locator('#dialogSubmit').click();await p.waitForFunction(()=>!$('dialog').open);
 assert.deepEqual((await call('GET',`/projects/${project}/legend-links`)).map(d=>[d.texto,d.equipamento]).sort(),[['DETECTOR MULTICRITÉRIO INSTALADO NA LAJE EM CAIXA',created.id],['PAINEL CONTROLE',null],['SENSOR PONTUAL TIPO S1','SDAI-001']]);
 assert.deepEqual(errors,[]);
 console.log('PASS legend approval UI');
}
main().catch(e=>{console.error(e);process.exitCode=1;}).finally(async()=>{await browser?.close();server?.kill();fs.rmSync(tmp,{recursive:true,force:true});});
