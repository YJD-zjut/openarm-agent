"""Self run or replay the first placement under the unmodified controller."""
from branch38 import Joined,read,sys,Path,task,Cards,attach,run,live35
mode,k=sys.argv[1:]
assert mode in ('FZ','OZ') and k in ('U3','K','P7','J7')
t=task(mode,k)
if mode=='FZ':t.sim_class=Joined
c=Cards(t,'CP')
attach(t,'self' if mode=='FZ' else 'replay')
if mode=='OZ':
 d=Path('runs')/read(Path('runs/FZ18f')/k/'run.json')['run']
 if not (d/'route.jsonl').exists():sys.exit(0)
 route=live35.json.loads((d/'route.jsonl').read_text().splitlines()[0])
 import numpy as np
 if np.linalg.norm(np.array(route['end'])-[0,0,.04]-route['start'])<=.5:sys.exit(0)
 i=next(a['i'] for a in read(d/'events.json')['calls'] if a['tool']=='place_on_support' and 'after' in a['result'])
 setup=t.setup
 t.setup=lambda:(*setup()[:3],i+1)
 def reply(x,p,send):
    from harness01.context import compact
    assert compact(x)==compact(read(d/f'{c.i}.visible.json'))
    a=read(d/f'{c.i}.native.json')
    a.pop('usage',None)
    return a
 live35.invoke=reply
run(k,experiment=t,model=c.model)
