import sys,types,ast, tempfile, pathlib, math, collections
import cv2,fitz,numpy as np
from pathlib import Path
root=Path.cwd(); sys.path.insert(0,str(root))
# Only strip imports for unavailable dependencies; actual image functions unchanged.
p=root/'bauen/importers.py'; tree=ast.parse(p.read_text()); tree.body=[n for n in tree.body if not (isinstance(n,ast.Import) and any(a.name=='ezdxf' for a in n.names) or isinstance(n,ast.ImportFrom) and n.module.startswith('ezdxf'))]
mod=types.ModuleType('bauen.importers');sys.modules[mod.__name__]=mod;exec(compile(tree,str(p),'exec'),mod.__dict__)
tasks=types.ModuleType('bauen.tasks');tasks.progress=lambda *a:None;sys.modules[tasks.__name__]=tasks
from bauen.detail_match import detail_matches
from bauen.text_validation import deduplicate_labels
p=root/'bauen/symbol_text.py'; tree=ast.parse(p.read_text());f=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='associate'); env=dict(math=math,defaultdict=collections.defaultdict);exec(compile(ast.Module(body=[f],type_ignores=[]),str(p),'exec'),env);associate=env['associate']
with tempfile.TemporaryDirectory() as tmp:
 path=Path(tmp)/'sample.pdf'; d=fitz.open();p=d.new_page(width=1000,height=400)
 for x,y in [(60,80),(350,80),(700,220),(930,320)]:
  p.draw_rect(fitz.Rect(x-3,y-3,x+3,y+3),color=(1,0,1),width=.6);p.draw_line((x-2,y),(x+2,y),color=(1,0,1),width=.6)
 d.save(path);d.close()
 box=dict(x=56/1000,y=76/400,width=8/1000,height=8/400)
 with fitz.open(path) as d:d[0].get_pixmap(matrix=fitz.Matrix(.5,.5)).save(Path(tmp)/'preview.png')
 try: old=mod.pdf_template_matches(Path(tmp)/'preview.png',box,.82)
 except ValueError:old=[]
 new,diag=detail_matches(path,0,box,.82)
 print('Synthetic small symbols: old=',len(old),'new=',len(new),diag,flush=True)
 assert len(new)==4 and all(any(math.hypot(m['x']*1000-x,m['y']*400-y)<2 for m in new) for x,y in [(60,80),(350,80),(700,220),(930,320)])
labels=[dict(x=.1,y=.1,height_pt=5),dict(x=.115,y=.1,height_pt=5)]
symbols=[dict(x=.101,y=.1),dict(x=.129,y=.1)]
assert [r['outcome'] for r in associate(labels,symbols,1000,1000)]==['matched','matched']
assert associate([labels[0]],[dict(x=.101,y=.1),dict(x=.102,y=.1)],1000,1000)[0]['outcome']=='ambiguous'
base=dict(origin='pdf-text',confidence=100,height_pt=5,code='TM1',x=.1,y=.1)
assert len(deduplicate_labels([base,dict(base,x=.105)],1000,1000))==2
print('Association and close native labels: PASS')
