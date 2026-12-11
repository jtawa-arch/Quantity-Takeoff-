"""Normalized per-page masks shared by manual, vector, raster, text and CAD paths."""
import math


def valid_box(value):
    if not isinstance(value,dict):raise ValueError('Desenhe uma área válida na planta.')
    keys=('x','y','width','height')
    if any(type(value.get(k)) not in (int,float) for k in keys):
        raise ValueError('Coordenadas da área inválidas.')
    box={k:float(value[k]) for k in keys}
    if (not all(math.isfinite(v) for v in box.values()) or min(box['x'],box['y'])<0 or
        min(box['width'],box['height'])<.0001 or box['x']+box['width']>1.00000001 or
        box['y']+box['height']>1.00000001):
        raise ValueError('A área deve ficar dentro da página.')
    return box


def contains(zone,x,y):
    return zone['x']<=x<=zone['x']+zone['width'] and zone['y']<=y<=zone['y']+zone['height']


def inside(zones,x,y,page=None):
    return any((page is None or z['page']==page) and contains(z,x,y) for z in zones)


def outside(zones,records,page=None):
    return [m for m in records if not inside(zones,m['x'],m['y'],m.get('page',page))]


def load(db,file_id,page=None):
    sql='SELECT * FROM exclusion_zones WHERE file_id=?'
    args=[file_id]
    if page is not None:sql+=' AND page=?';args.append(page)
    return [dict(r) for r in db.execute(sql+' ORDER BY created,id',args)]
