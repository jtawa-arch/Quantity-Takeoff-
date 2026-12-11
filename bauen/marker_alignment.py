"""Re-anchor old text-based marks only when both the code and geometry agree."""
from collections import Counter
import json
from math import hypot
from .db import now, audit
from .quantity_audit import Nearby
from .agent_validation import validate


def alignment_preview(page,marks,rules_for_code):
    saved=Nearby(page['width'],page['height'])
    for mark in marks:
        saved.add(mark)
    pairs=[]
    for (x,y),e in page['associations'].items():
        centre=dict(x=x,y=y)
        label=dict(x=e['label_x'],y=e['label_y'])
        nearby={m['id']:m for anchor in (centre,label) for m in saved.neighbors(anchor)}
        if len(nearby)!=1:
            continue
        mark=next(iter(nearby.values()))
        if mark['source']!='pdf-text' or mark['status']=='rejected' or mark['code']!=e['code']:
            continue
        rule=rules_for_code(e['code'])
        if not rule or mark['category_id'] not in {rule['category_id'],*rule['compatible_categories']}:
            continue
        shift=hypot((x-mark['x'])*page['width'],(y-mark['y'])*page['height'])
        if shift<.25:
            continue
        pairs.append(dict(x=x,y=y,rule=rule,id=mark['id'],shift=round(shift,2)))
    use=Counter(r['id'] for r in pairs)
    accepted,_=validate(page,[r for r in pairs if use[r['id']]==1])
    return accepted


def apply_alignment(db,project,rows):
    for r in rows:
        before=dict(db.execute('SELECT * FROM marks WHERE id=?',(r['id'],)).fetchone())
        attrs=json.loads(before['attrs'])
        attrs['symbol_anchor']=dict(x=r['x'],y=r['y'],size_pt=r['size_pt'],bbox=r['bbox'],method='vector-centre')
        db.execute('UPDATE marks SET x=?,y=?,attrs=?,version=version+1,updated=? WHERE id=?',
                   (r['x'],r['y'],json.dumps(attrs,ensure_ascii=False),now(),r['id']))
        audit(db,project,'agent.align',r['id'],before=before,after=dict(x=r['x'],y=r['y'],shift_pt=r['shift']))
