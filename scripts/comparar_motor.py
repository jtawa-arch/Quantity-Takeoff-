"""Replay a fixed synthetic case and a visually inspected real region. No DB writes.

--motor-root can point to an extracted older BAUEN release for a fair replay:
releases before 0.19.0 run their hybrid engine, newer ones the layered search.
Outputs are exclusive: choose a new --saida rather than overwrite evidence.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--motor-root',type=Path,default=ROOT)
    parser.add_argument('--saida',type=Path,required=True)
    args=parser.parse_args()
    # Import the selected engine, but always use THIS release's fixed fixtures.
    sys.path.insert(0,str(ROOT/'benchmarks'))
    from fixtures import fixture
    sys.path.insert(0,str(args.motor_root.resolve()))
    from bauen import __version__
    from bauen.evaluation import match_points
    import fitz
    try:
        from bauen.symbol_search import search
        names=('symbol_search.py','signature.py','sheet.py','raster_match.py')
    except ImportError:
        from bauen.hybrid_match import find_hybrid_matches
        names=('vector_match.py','hybrid_match.py','importers.py','geometric_match.py');search=None
    def norm(box,W,H):return dict(zip(('x','y','width','height'),[v/s for v,s in zip(box,(W,H,W,H))]))
    def evaluate(path,case,sample,region,truth,W,H,tolerance):
        expected=[dict(x=x/W,y=y/H) for x,y in truth];reports=[]
        sheet=(path,hashlib.sha256(path.read_bytes()).hexdigest(),0)
        with fitz.open(path) as d:
            png=Path(tmp)/('page-'+str(len(results))+'.png')
            d[0].get_pixmap(matrix=fitz.Matrix(min(2,3600/max(W,H)),min(2,3600/max(W,H)))).save(png)
        start=time.perf_counter()
        if search:found=search(sheet,norm(sample,W,H),sheet,region=norm(region,W,H));diag=found.report
        else:found,diag=find_hybrid_matches(path,0,png,norm(sample,W,H),region=norm(region,W,H))
        elapsed=time.perf_counter()-start
        paired=match_points(expected,found,W,H,tolerance)
        tp=len(paired);fp=len(found)-tp;fn=len(expected)-tp
        reports.append(dict(method='layers' if search else 'hybrid',tp=tp,fp=fp,fn=fn,
            precision=tp/(tp+fp) if tp+fp else None,recall=tp/len(expected),
            seconds=round(elapsed,3),candidates=list(found),diagnostics=diag))
        return dict(case=case,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
            expected=len(truth),region_pt=region,sample_pt=sample,tolerance_pt=tolerance,results=reports)
    results=[]
    with tempfile.TemporaryDirectory() as tmp:
        synthetic=Path(tmp)/'synthetic.pdf';places=fixture(synthetic)
        results.append(evaluate(synthetic,'sintetico-rotacao-escala-agrupamento',[35,40,20,20],[0,0,360,250],[(x,y) for x,y,_,_ in places],360,250,1.5))
        spec=json.loads((ROOT/'benchmarks/icda_recorte.json').read_text(encoding='utf-8'))
        original=ROOT/spec['file']
        if not original.is_file():print('Prancha ICDA não instalada: só o caso sintético foi comparado.')
        elif hashlib.sha256(original.read_bytes()).hexdigest()!=spec['sha256']:raise ValueError('Original ICDA diferente do anotado.')
        else:results.append(evaluate(original,spec['case'],spec['sample_pt'],spec['region_pt'],spec['expected_centers_pt'],spec['width_pt'],spec['height_pt'],spec['tolerance_pt']))
    result={'version':__version__,
        'module_sha256':{name:hashlib.sha256((args.motor_root/'bauen'/name).read_bytes()).hexdigest() for name in names if (args.motor_root/'bauen'/name).is_file()},
        'scope':'Um caso sintético de desenvolvimento e um recorte real inspecionado pelo assistente. Sem certificação humana, sem generalização ao acervo.',
        'cases':results}
    with args.saida.open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2,allow_nan=False);f.write('\n')
    for case in results:
        for r in case['results']:print(f"{__version__} {case['case']} {r['method']}: TP {r['tp']} FP {r['fp']} FN {r['fn']} ({r['seconds']}s)")


if __name__=='__main__':main()
