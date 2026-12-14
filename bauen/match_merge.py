"""Conciliação de resultados de várias amostras sobre a mesma planta.

Comparação em pontos do PDF, nunca em frações arbitrárias da página;
com isso dois equipamentos próximos não são descartados por engano
em folhas A0 alongadas.
"""
from math import hypot


def merge_new_matches(matches, old, manual, page_width, page_height, template):
    W=float(page_width);H=float(page_height)
    symbol_size=min(float(template['width'])*W,float(template['height'])*H)
    dist=max(3.5,symbol_size*.47)
    accepted=[];suppressed=0;cells={}      # Só as marcas das células vizinhas são comparadas.
    def place(mark):
        x,y=mark['x']*W,mark['y']*H
        return x,y,int(x//dist),int(y//dist)
    def keep(mark):
        x,y,i,j=place(mark);cells.setdefault((i,j),[]).append((x,y))
    def taken(mark):
        x,y,i,j=place(mark)
        return any(hypot(x-a,y-b)<dist for u in (i-1,i,i+1) for v in (j-1,j,j+1) for a,b in cells.get((u,v),()))
    for mark in (*old,*manual):keep(mark)
    for match in sorted(matches,key=lambda m:m['score'],reverse=True):
        if taken(match):suppressed+=1
        else:accepted.append(match);keep(match)
    return accepted,suppressed
