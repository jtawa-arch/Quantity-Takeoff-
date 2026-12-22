import io
import json
import re
from collections import Counter
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter
from .db import now
from . import __version__, floors, settings

STATUS={'pending':'Pendente','confirmed':'Confirmado','rejected':'Excluído'}

def origin(mark):
    """De onde veio a ocorrência: marcada à mão, achada pelo sistema ou conferida por um agente de IA."""
    if mark['source']=='manual':return 'Manual'
    return 'Validado por IA' if mark['attrs'].get('survey',{}).get('origem','').startswith('agente') else 'Automático'

def safe(value):
    # Desarma fórmulas em textos de CAD, nomes e observações não confiáveis.
    if isinstance(value,str) and value.startswith(('=','+','-','@','\t','\r')): return "'"+value
    return value

def bold(sheet):
    for cell in sheet[sheet.max_row]:cell.font=Font(bold=True)

def named(level):
    """Nome do pavimento como sai na planilha; o tipo leva de qual a qual pavimento vale, e o andar dele
    escolhido no filtro sai pelo número: 'Pavimento 8 (Tipo 1)'."""
    if level.get('andar'):return served_floor(level,level['andar'])
    span=level.get('intervalo');name=level['pavimento'] or floors.NONE
    return f"{name} ({span['de']}º ao {span['ate']}º)" if span else name

def served_floor(level,k):
    """Um dos andares que um pavimento repetido atende: o 8 do Pavimento tipo 1 é 'Pavimento 8 (Tipo 1)'."""
    word='Subsolo' if floors.plain(level['pavimento']).startswith('SUB') else 'Pavimento'
    return f"{word} {k} ({re.sub(r'^Pavimento tipo','Tipo',level['pavimento'])})"

def served(level):
    """Os pavimentos que um pavimento repetido atende, um a um, quando o intervalo diz quais são: o tipo do
    7º ao 10º sai como 'Pavimento 7 (Tipo 1)' até 'Pavimento 10 (Tipo 1)'. Sem intervalo, ou com menos vezes
    que andares, não dá para saber quais: fica uma seção só, com as repetições."""
    span,n=level.get('intervalo'),level.get('repeticoes',1)
    if not span or n<2 or n!=span['ate']-span['de']+1:return []
    return [served_floor(level,k) for k in range(span['de'],span['ate']+1)]

def tab(level,book):
    """Nome da aba de um pavimento repetido, no limite do Excel: 'Tipo 1 (1º ao 10º)' ou 'Subsolo 2 (×2)'."""
    span=level.get('intervalo');name=re.sub(r'^Pavimento tipo','Tipo',level['pavimento'])
    title=re.sub(r'[\[\]:*?/\\]','-',f"{name} ({span['de']}º ao {span['ate']}º)" if span else f"{name} (×{level['repeticoes']})")[:31]
    taken={sheet.title.lower() for sheet in book};base=title;n=2
    while title.lower() in taken:title=f'{base[:31-len(str(n))-1]} {n}';n+=1
    return title

def payload(db,project,scope,floor=None,andar=None):
    """Conteúdo das exportações. ``floor`` limita às plantas de um pavimento ('' são as sem pavimento).

    Por pavimento, as quantidades de uma vez e as repetições; no total, cada ocorrência vale as repetições
    do seu pavimento. ``andar``, junto com o pavimento tipo, é um dos andares que ele atende (o 8 do tipo
    do 7º ao 10º): sai só esse andar, com a planta do tipo contada uma vez."""
    of_floor,args=('',(project['id'],)) if floor is None else (' AND f.pavimento=?',(project['id'],floor))
    rows=[dict(r) for r in db.execute(f'''SELECT m.*,f.name file_name,f.sha256,f.pavimento,c.name item,c.discipline
      FROM marks m JOIN files f ON f.id=m.file_id LEFT JOIN catalog c ON c.id=m.category_id
      WHERE f.project_id=? AND f.removed=0{of_floor} AND {scope.marks('m.category_id')} ORDER BY {floors.ORDER},m.created''',args)]
    plants=[dict(r) for r in db.execute(f'SELECT * FROM files f WHERE f.project_id=? AND f.removed=0{of_floor} ORDER BY {floors.ORDER}',args)]
    levels={p['pavimento']:{} for p in plants}
    repeated={} if andar is not None else floors.repeats(db,project['id']);times=lambda name:repeated.get(name,1);spans=floors.spans(db,project['id'])
    for r in rows:
        if r['status']=='rejected':continue
        item=levels[r['pavimento']].setdefault(r['category_id'],{'external_item_id':r['category_id'],'discipline':r['discipline'],'description':r['item'],'unit':'un','quantity':0,'pending':0})
        item['quantity' if r['status']=='confirmed' else 'pending']+=1
    counts=Counter()
    for r in rows:
        if r['status']=='confirmed':counts[(r['category_id'],r['discipline'],r['item'])]+=times(r['pavimento'])
    rule='Somente marcações confirmadas de plantas ativas; uma ocorrência = uma unidade.'
    if any(times(name)>1 for name in levels):rule+=' Em pavimento repetido, a quantidade de um pavimento é multiplicada pelas repetições.'
    by_code={}
    telecom={'confirmed_positions':0,'confirmed_points_rj45':0,
             'pending_positions':0,'pending_points_rj45':0}
    for mark in rows:
        if mark['status'] not in ('confirmed','pending'):continue
        attrs=json.loads(mark['attrs'])
        evidence=attrs.get('nomenclature_validation',{})
        if evidence.get('family')!='RJ45':continue
        prefix='confirmed' if mark['status']=='confirmed' else 'pending'
        code=evidence.get('code','');n=times(mark['pavimento'])
        item=by_code.setdefault(code,dict(code=code,confirmed_positions=0,confirmed_points_rj45=0,pending_positions=0,pending_points_rj45=0))
        item[prefix+'_positions']+=n
        item[prefix+'_points_rj45']+=int(evidence.get('points_rj45',0))*n
        telecom[prefix+'_positions']+=n
        telecom[prefix+'_points_rj45']+=int(evidence.get('points_rj45',0))*n
    return {'schema_version':'1.0','application':'BAUEN Quantitativos','application_version':__version__,
      'project':settings.public(project),'exported_at':now(),'quantity_rule':rule,
      'integration_status':'Arquivo de intercâmbio; sem vínculo com BAUEN Orçamentos.',
      'disciplines':list(scope.disciplines),'out_of_scope_marks':scope.hidden(db,project['id']),
      'telecom_nomenclature':telecom,'telecom_by_code':sorted(by_code.values(),key=lambda v:v['code']),
      'floor_filter':floor,'floor_number':andar,
      'floors':[{'pavimento':name,**({'andar':andar} if andar is not None else {}),'repeticoes':times(name),'intervalo':floors.interval(spans.get(name)),'files':[p['name'] for p in plants if p['pavimento']==name],
        'items':sorted(items.values(),key=lambda i:(i['discipline'] or '',i['description'] or ''))} for name,items in levels.items()],
      'items':[{'external_item_id':i,'discipline':d,'description':n,'unit':'un','quantity':q} for (i,d,n),q in counts.items()],
      'occurrences':[dict(r,attrs=json.loads(r['attrs'])) for r in rows],
      'exclusion_zones':[dict(r) for r in db.execute('SELECT z.* FROM exclusion_zones z JOIN files f ON f.id=z.file_id WHERE f.project_id=? AND f.removed=0'+of_floor,args)],
      'removed_files':[dict(id=r['id'],name=r['name'],sha256=r['sha256']) for r in db.execute('SELECT * FROM files f WHERE f.project_id=? AND f.removed=1'+of_floor,args)],
      'files':[dict(id=r['id'],name=r['name'],pavimento=r['pavimento'],sha256=r['sha256'],kind=r['kind'],status=r['status'],
        metadata=json.loads(r['metadata'])) for r in plants]}

def workbook(data,history):
    wb=Workbook(); summary=wb.active;summary.title='Quantitativo confirmado'
    summary.append(['Código externo','Disciplina','Equipamento','Unidade','Quantidade confirmada'])
    for r in data['items']:summary.append([safe(v) for v in [r['external_item_id'],r['discipline'],r['description'],'un',r['quantity']]])
    levels=data.get('floors',[]);split=data.get('floor_filter') is not None or any(level['pavimento'] for level in levels)
    repeated=[level for level in levels if level.get('repeticoes',1)>1]
    if split:
        # Uma seção por pavimento, cada uma fechada pelo seu total. O tipo que diz quais pavimentos atende
        # sai um por um, com as quantidades da mesma planta; o repetido sem isso fica numa seção só, e então
        # cada linha mostra um pavimento, as repetições e o total multiplicado.
        sections=[]
        for level in levels:sections+=[(name,level,1) for name in served(level)] or [(named(level),level,level.get('repeticoes',1))]
        multiplied=any(n>1 for _,_,n in sections)
        sheet=wb.create_sheet('Por pavimento')
        sheet.append(['Pavimento','Código externo','Equipamento','Unidade','Confirmados','Pendentes',*(['Repetições','Total confirmados','Total pendentes'] if multiplied else [])])
        def times(n,values):return [n,*(v*n for v in values)] if multiplied else []
        totals=[]
        for name,level,n in sections:
            for i in level['items']:sheet.append([safe(v) for v in [name,i['external_item_id'],i['description'] or 'Sem classificação','un',i['quantity'],i['pending'],*times(n,(i['quantity'],i['pending']))]])
            once=[sum(i[key] for i in level['items']) for key in ('quantity','pending')]
            totals.append([v*n for v in once])
            sheet.append([safe('Total · '+name),None,None,None,*once,*times(n,once)]);bold(sheet)
        if len(sections)>1:
            # O total do projeto é o do prédio: com repetição, só nas colunas multiplicadas.
            sheet.append(['Total do projeto',None,None,None,*([None]*3 if multiplied else []),*map(sum,zip(*totals))]);bold(sheet)
        # Cada pavimento repetido tem a sua aba: um pavimento, as repetições e o total de todos eles.
        for level in repeated:
            n=level['repeticoes'];own=wb.create_sheet(tab(level,wb))
            own.append(['Código externo','Equipamento','Unidade','Um pavimento: confirmados','Um pavimento: pendentes','Repetições','Total confirmados','Total pendentes'])
            for i in level['items']:own.append([safe(v) for v in [i['external_item_id'],i['description'] or 'Sem classificação','un',i['quantity'],i['pending'],n,i['quantity']*n,i['pending']*n]])
            once=[sum(i[key] for i in level['items']) for key in ('quantity','pending')]
            own.append([safe('Total · '+named(level)),None,None,*once,n,*(v*n for v in once)]);bold(own)
    for status,title in [('confirmed','Ocorrências confirmadas'),('pending','Pendências'),('rejected','Excluídos')]:
        sheet=wb.create_sheet(title)
        sheet.append(['ID','Arquivo','SHA-256','Página','Disciplina','Equipamento','Origem','Bloco','Layer','X normalizado','Y normalizado','Atributos','Observação','Atualização UTC','Pavimento','Levantamento','Confiança','Motivo'])
        for r in data['occurrences']:
            if r['status']!=status:continue
            survey=r['attrs'].get('survey',{});score=survey.get('confianca',r['attrs'].get('score'))
            sheet.append([safe(v) for v in [r['id'],r['file_name'],r['sha256'],r['page']+1,r['discipline'],r['item'],r['source'],r['block'],r['layer'],r['x'],r['y'],json.dumps(r['attrs'],ensure_ascii=False),r['note'],r['updated'],r.get('pavimento') or None,
                          origin(r),score,survey.get('motivo')]])
            if score is not None:sheet.cell(sheet.max_row,17).number_format='0%'
    info=wb.create_sheet('Critérios e arquivos');info.append(['Campo','Valor'])
    info.append(['Projeto',safe(data['project']['name'])]);info.append(['Gerado UTC',data['exported_at']]);info.append(['Critério',data['quantity_rule']])
    info.append(['Versão do aplicativo',data.get('application_version',__version__)])
    if data.get('disciplines'):info.append(['Disciplina',safe(', '.join(data['disciplines']))])
    if split:info.append(['Pavimento','Todos' if data.get('floor_filter') is None else safe('Só '+(', '.join(map(named,levels)) or data['floor_filter'] or floors.NONE))])
    for level in repeated:info.append(['Pavimento repetido',safe(f"{named(level)}: {level['repeticoes']} vezes")])
    if data.get('out_of_scope_marks'):info.append(['Fora desta exportação',f"{data['out_of_scope_marks']} marcações de outras disciplinas continuam guardadas no projeto."])
    info.append(['Importante','Pendências e excluídos não entram no total. Não inclui metragem de cabos ou áreas.'])
    for f in data['files']:
        info.append(['Arquivo',safe(f['name'])])
        if split:info.append(['Pavimento da planta',safe(f['pavimento'] or floors.NONE)])
        info.append(['Estado',f['status']]);info.append(['SHA-256',f['sha256']])
        for warning in f['metadata'].get('warnings',[]):info.append(['Conferência',safe(warning)])
    for f in data.get('removed_files',[]):info.append(['Planta removida (fora dos totais)',safe(f['name'])])
    for z in data.get('exclusion_zones',[]):info.append(['Área excluída',safe(f"{z['name']} | arquivo {z['file_id']} | página {z['page']+1} | {z['x']},{z['y']},{z['width']},{z['height']}")])
    quality=wb.create_sheet('Qualidade do levantamento')
    quality.append(['Indicador','Quantidade'])
    for status,title in [('confirmed','Confirmadas'),('pending','Pendentes'),('rejected','Rejeitadas')]:
        quality.append([title,sum(r['status']==status for r in data['occurrences'])])
    quality.append(['Sem categoria',sum(not r['category_id'] for r in data['occurrences'])])
    quality.append(['Arquivos analisados',len(data['files'])])
    quality.append(['Observação','Totais não representam precisão/recall sem gabarito manual.'])
    if any(data.get('telecom_nomenclature',{}).values()):
        telecom=wb.create_sheet('Pontos RJ45')
        telecom.append(['Indicador baseado em nomenclatura','Quantidade'])
        names={'confirmed_positions':'Posições confirmadas com TMn',
               'confirmed_points_rj45':'Pontos RJ-45 confirmados com TMn',
               'pending_positions':'Posições pendentes com TMn',
               'pending_points_rj45':'Pontos RJ-45 pendentes com TMn'}
        for key,label in names.items():telecom.append([label,data['telecom_nomenclature'][key]])
        telecom.append([])
        telecom.append(['Código','Posições confirmadas','RJ45 confirmados','Posições pendentes','RJ45 pendentes'])
        for row in data.get('telecom_by_code',[]):telecom.append([safe(row['code']),row['confirmed_positions'],row['confirmed_points_rj45'],row['pending_positions'],row['pending_points_rj45']])
        telecom.append(['Critério','TM2 = 1 posição e 2 RJ-45; somente evidências revisadas/confirmadas são quantitativo final.'])
    audit=wb.create_sheet('Histórico');audit.append(['Data UTC','Ação','Entidade','Antes','Depois','Quem','Motivo'])
    for r in history: audit.append([safe(r[k]) for k in ['created','action','entity_id','before_json','after_json','author','reason']])
    for sheet in wb:
        sheet.freeze_panes='A2';sheet.auto_filter.ref=sheet.dimensions
        for cell in sheet[1]:cell.font=Font(color='FFFFFF',bold=True);cell.fill=PatternFill('solid',fgColor='1859D1');cell.alignment=Alignment(vertical='center')
        sheet.row_dimensions[1].height=30
        for col in sheet.columns:
            width=min(65,max(14,max(len(str(c.value or '')) for c in list(col)[:150])+2))
            sheet.column_dimensions[get_column_letter(col[0].column)].width=width
    out=io.BytesIO();wb.save(out);out.seek(0);return out
