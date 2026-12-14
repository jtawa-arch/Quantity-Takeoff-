import {$, state, quickActions, esc, count, equipmentName} from './context.js';
import {actions} from './registry.js';

export function initialize(){
    const button=$('readingAgentsBtn');
    quickActions.push(['Agentes da prancha','leitura identificação quantitativo auditor PDF','readingAgentsBtn','']);
    const bar=document.createElement('div');
    bar.className='symbol-text-bar';
    bar.hidden=true;
    const caption=document.createElement('span');
    function control(label){
        const item=document.createElement('button');
        item.type='button';
        item.textContent=label;
        return item;
    }
    const results=control('Resultados'), close=control('Encerrar');
    const previous=control('Anterior'), next=control('Próxima');
    bar.append(caption,results,close,previous,next);
    $('viewer').append(bar);
    let result=null, origin=null;
    function clear(){
        result=null;
        bar.hidden=true;
        $('agentOverlay')?.remove();
    }
    function draw(group, inspect=false){
        $('agentOverlay')?.remove();
        const ns='http://www.w3.org/2000/svg';
        const layer=document.createElementNS(ns,'g');
        layer.id='agentOverlay';
        layer.style.pointerEvents='none';
        const page=state.file.metadata.pages[state.page];
        function place(x,y,diameter){
            const circle=document.createElementNS(ns,'circle');
            const r=diameter?diameter*state.baseW/(2*page.width):1.5;
            for(const [key,value] of Object.entries({cx:x*state.baseW,cy:y*state.baseH,r,
                    fill:'none',stroke:'#ff931f','stroke-width':1.6,'vector-effect':'non-scaling-stroke'})){
                circle.setAttribute(key,value);
            }
            layer.append(circle);
        }
        if(!inspect)for(const [x,y] of group.points)place(x,y);
        $('plan').append(layer);
        caption.textContent=group.name+' · '+group.points.length;
        previous.hidden=next.hidden=!inspect || group.points.length<2;
        if(inspect){
            let index=0;
            function focus(delta){
                index=(index+delta+group.points.length)%group.points.length;
                const [x,y]=group.points[index], w=100;
                const viewer=$('viewer'), h=w*viewer.clientHeight/Math.max(1,viewer.clientWidth);
                layer.replaceChildren();
                place(x,y,group.evidence?.[index]?.size_pt);
                state.view={x:x*state.baseW-w/2,y:y*state.baseH-h/2,w,h};
                actions.applyView();
                const e=group.evidence?.[index];
                const detail=e?.source?' · '+e.source+(e.outline_source?' + '+e.outline_source:'')+' · '+e.shape+' a '+e.distance+' pt · padrão em '+e.repetitions+' posições':'';
                caption.textContent=group.name+' · '+(index+1)+' de '+group.points.length+detail;
            }
            previous.onclick=()=>focus(-1);
            next.onclick=()=>focus(1);
            focus(0);
        }
        bar.hidden=false;
    }
    function show(){
        if(!result)return;
        const {words,paths,images,groups}=result;
        const list=groups.map((g,i)=>'<button type="button" data-group="'+i+'"><b>'+esc(g.name)+'</b><span>'+esc(g.evidence)+' · '+g.points.length+'</span></button>').join('');
        const {quantities,alerts,validated,review,alignments}=result;
        const byCode=new Map();
        for(const row of validated){
            const code=row.rule.code;
            if(!byCode.has(code))byCode.set(code,[]);
            byCode.get(code).push(row);
        }
        const codes=[...byCode.keys()].sort(), telecom=validated.some(r=>r.rule.points_rj45);
        const report=codes.map((code,i)=>{
            const rows=byCode.get(code);
            const ports=rows.reduce((sum,r)=>sum+r.rule.points_rj45,0);
            return '<tr><td>'+esc(code)+'</td><td class="num">'+rows.length+'</td>'+(telecom?'<td class="num">'+ports+'</td>':'')+'<td><button type="button" data-valid="'+i+'">Ver evidências</button></td></tr>';
        }).join('');
        const issues=alerts.map(a=>({...a,points:[...a.points],evidence:a.points.map(()=>null)}));
        for(const row of review){
            let group=issues.find(g=>g.name===row.reason);
            if(!group){group={name:row.reason,points:[],evidence:[]};issues.push(group);}
            group.points.push([row.x,row.y]);
            group.evidence.push(row);
        }
        const warnings=issues.map((a,i)=>'<button type="button" data-alert="'+i+'"><b>'+esc(a.name)+'</b><span>'+a.points.length+' posições · localizar</span></button>').join('');
        const saved=quantities.filter(q=>q.confirmed.length||q.pending.length);
        const savedRows=saved.map(q=>'<p>'+esc(equipmentName(q))+' · '+q.confirmed.length+' confirmadas · '+q.pending.length+' pendentes</p>').join('');
        actions.modal('Agentes da prancha · página '+(state.page+1),
            '<h3>'+count(validated.length,'nova posição encontrada','novas posições encontradas')+'</h3>'+
            '<p>Código e símbolo exclusivos, com distância semelhante em pelo menos três posições. Exclua legendas e detalhes em Ferramentas antes de incluir. As posições entram como pendentes.</p>'+
            (report?'<div class="symbol-text-table"><table><thead><tr><th>Código</th><th class="num">Posições</th>'+(telecom?'<th class="num">RJ45</th>':'')+'<th>Planta</th></tr></thead><tbody>'+report+'</tbody></table></div>':'')+
            (alignments.length?'<button type="button" id="inspectAlignment">Conferir '+alignments.length+' marcações a centralizar</button>':'')+
            '<details><summary>Revisão · '+issues.length+' tipos de ocorrência</summary><div class="symbol-text-rows">'+(warnings||'Nenhuma ocorrência sinalizada.')+'</div></details>'+
            '<details><summary>Quantitativo já salvo</summary>'+(savedRows||'Nenhuma posição salva fora das áreas excluídas.')+'</details>'+
            '<details><summary>Leitura e identificação · '+groups.length+' grupos</summary><p>'+words+' leituras de texto e códigos · '+paths+' traçados · '+images+' imagens.</p>'+
            (images?'<p>Use a investigação com OCR para analisar textos nas imagens da prancha.</p>':'')+
            '<div class="symbol-text-rows">'+(list||'Nenhum grupo identificado.')+'</div></details>'+
            '<button type="button" id="agentOCR">Investigar outros códigos com OCR</button>',
            (validated.length||alignments.length)?async()=>{
                if(!origin||state.file?.id!==origin.id||state.page!==origin.page)throw Error('A página mudou. Analise novamente.');
                const added=await actions.api('/files/'+origin.id+'/reading-agents',{method:'POST',
                    body:JSON.stringify({page:origin.page,apply_key:result.validation_key})});
                clear();await actions.loadFile();actions.toast([added.added&&count(added.added,'posição entrou como pendente','posições entraram como pendentes'),added.aligned&&count(added.aligned,'marcação centralizada','marcações centralizadas')].filter(Boolean).join(' · ')+'.');
            }:null,(alignments.length?'Aplicar · '+validated.length+' novas e '+alignments.length+' ajustes':'Adicionar '+validated.length));
        function locate(group,inspect){
            $('dialog').close();
            draw(group,inspect);
        }
        const alignButton=$('inspectAlignment');
        if(alignButton)alignButton.onclick=()=>locate({name:'Centro corrigido',points:alignments.map(r=>[r.x,r.y]),evidence:alignments},true);
        const content=$('dialogContent');
        content.querySelectorAll('[data-group]').forEach(b=>b.onclick=()=>locate(groups[Number(b.dataset.group)],false));
        content.querySelectorAll('[data-alert]').forEach(b=>b.onclick=()=>locate(issues[Number(b.dataset.alert)],true));
        content.querySelectorAll('[data-valid]').forEach(b=>b.onclick=()=>{
            const code=codes[Number(b.dataset.valid)], rows=byCode.get(code);
            locate({name:code,points:rows.map(r=>[r.x,r.y]),evidence:rows},true);
        });
        $('agentOCR').onclick=()=>{$('dialog').close();clear();$('symbolTextBtn').click();};
    }
    results.onclick=show;
    close.onclick=clear;
    window.addEventListener('bauen-page-change',clear);
    button.onclick=()=>actions.run(async()=>{
        const id=state.file?.id,page=state.page;
        if(state.file?.kind!=='pdf')throw Error('Abra uma prancha PDF para testar os agentes.');
        clear();
        const data=await actions.api('/files/'+id+'/reading-agents',{method:'POST',body:JSON.stringify({page})});
        if(state.file?.id===id&&state.page===page){result=data;origin={id,page};show();}
    },'Analisando a prancha e conferindo quantidades…');
}
