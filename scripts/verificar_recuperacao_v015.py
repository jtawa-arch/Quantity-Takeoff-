"""Offline regression: same real PDF, historical OCR candidates as proxy, NOT human truth."""
import json,sys,types,math
from pathlib import Path
from collections import Counter
import fitz
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
# This isolated test does not exercise Flask or actual OCR.
tasks=types.ModuleType('bauen.tasks');tasks.progress=lambda *a:None;sys.modules[tasks.__name__]=tasks
from bauen.code_ocr import color_mask,read_codes
from bauen.code_recovery import recover_codes
from bauen.text_validation import default_rules,code_for
root=Path(__file__).resolve().parents[1]
base=json.loads((root/'benchmarks/hsbc/resultado_v0.12.1.json').read_text())
path=root/'benchmarks/hsbc/original.pdf'
region=dict(x=0,y=0,width=1,height=1)
# Force the offline contour-only pass, regardless of installed OCR.
import bauen.code_ocr as ocr
ocr.engine=lambda: (_ for _ in ()).throw(ImportError('isolated contour test'))
_,symbols,_,diag,(W,H)=read_codes(path,0,default_rules(),region)
seeds=[];held=[];counts=Counter()
for l in base['labels']:
    r=dict(l,x=l['label_x'],y=l['label_y'])
    if r['confidence']>=98 and counts[r['code']]<3:
        seeds.append(r);counts[r['code']]+=1
    else:held.append(r)
with fitz.open(path) as d:
    found,report=recover_codes(d[0],seeds,symbols,default_rules(),region,'magenta',color_mask,code_for)
correct=wrong=unverified=0
for r in found:
    near=sorted((math.hypot((r['x']-l['x'])*W,(r['y']-l['y'])*H),i) for i,l in enumerate(held))
    if not near or near[0][0]>4:unverified+=1
    elif held[near[0][1]]['code']==r['code']:correct+=1
    else:wrong+=1
result=dict(seed_counts=dict(counts),historical_holdout=len(held),outlines=len(symbols),recovered=len(found),agree_with_historical=correct,disagree_with_historical=wrong,not_in_historical=unverified,report=report,warning='Historical OCR candidates are not human ground truth; no production accuracy claim.')
print(json.dumps(result,indent=2));(root/'docs/RESULTADO_v0.15.0_HSBC.json').write_text(json.dumps(result,indent=2)+'\n')
