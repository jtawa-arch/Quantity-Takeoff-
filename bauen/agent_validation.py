"""Admit repeated, unambiguous code/symbol pairs after spatial reconciliation."""
from collections import defaultdict
import json
from math import hypot
from .db import uid, now, audit


def validate(page,candidates):
    cohorts=defaultdict(list)
    nearby_legend=[w for w in page['words'] if w['text'].strip(' :').upper() in ('LEGENDA','LEGENDAS','SIMBOLOGIA')]
    # Include saved positions as observations of the same page pattern.
    for e in page['associations'].values():
        cohorts[(e['code'], e['signature'], e.get('outline_source'))].append(e)
    validated=[]
    review=[]
    for item in candidates:
        x,y=item['x'],item['y']
        e=page['associations'][(x,y)]
        similar=[r for r in cohorts[(e['code'], e['signature'], e.get('outline_source'))]
                 if abs(r['distance']-e['distance'])<=max(1.2,e['height']*.35)]
        positions={(round(r['label_x']*page['width']/4),round(r['label_y']*page['height']/4)) for r in similar}
        reason=None
        if any(hypot((x-w['x'])*page['width'],(y-w['y'])*page['height'])<100 for w in nearby_legend):
            reason='Próximo ao título de uma legenda'
        elif len(positions)<3:
            reason='Padrão de símbolo e distância com menos de três ocorrências'
        record=dict(item,size_pt=e['size_pt'],source=e['source'],shape=e['signature'][0],distance=e['distance'],
                    repetitions=len(positions),label_x=e['label_x'],label_y=e['label_y'],
                    outline_source=e.get('outline_source'), bbox=e.get('bbox'))
        if reason:
            review.append(dict(record,reason=reason))
        else:
            validated.append(record)
    return validated,review


def save_validated(db,file,page,rows):
    """Grava os achados como pendentes. Quanto mais o padrão se repete na folha, maior a pontuação."""
    for r in rows:
        rule=r['rule']
        details={key:value for key,value in r.items() if key!='rule'}
        evidence=dict(rule,category_from_text=rule['category_id'],source=r['source'],outcome='matched',
                      review_required=False,label_x=r['label_x'],label_y=r['label_y'])
        attrs=json.dumps(dict(agent_validation=details,nomenclature_validation=evidence,engine='agents-v1',method='symbol-text',
                              score=round(.90+.01*min(9,r['repetitions']-2),2)),ensure_ascii=False)
        mark_id=uid()
        stamp=now()
        db.execute("""INSERT INTO marks(id,file_id,page,x,y,category_id,source,source_key,attrs,status,note,created,updated)
                      VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                   (mark_id,file['id'],page,r['x'],r['y'],rule['category_id'],'pdf-text',
                    f"agent:{page}:{r['x']:.9f}:{r['y']:.9f}",attrs,'pending',
                    rule['code']+' · Código, símbolo e repetição conferem; falta confirmar.',stamp,stamp))
        audit(db,file['project_id'],'agent.validate',mark_id,after=json.loads(attrs))
