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
    accepted=[];suppressed=0
    def near(a,b):
        return hypot((a['x']-b['x'])*W,(a['y']-b['y'])*H)<dist
    for match in sorted(matches,key=lambda m:m['score'],reverse=True):
        if any(near(match,m) for m in (*old,*manual,*accepted)):
            suppressed+=1
        else:
            accepted.append(match)
    return accepted,suppressed
