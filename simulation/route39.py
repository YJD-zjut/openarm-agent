"""Historical replay only. Keep IDs episode-local and issue tools through same protections."""
from branch38 import task,attach,Joined,put,read,sys,Path
mode,k=sys.argv[1:]
assert mode in ('NO','NM')
rows=read(Path('../../d39/source')/k/'tools.json')
t=task(mode,k)
if mode=='NM':t.sim_class=Joined
attach(t,'replay')
cfg,*_=t.setup()
s=t.sim_class(cfg)
t.started(s)
e=dict(requests=[],calls=[],termination='replay')
import time
start=time.monotonic()
try:
 for i,(n,a) in enumerate(rows):
    for key in ('preview_id','snapshot_id','target_id','object_id'):
        if key not in a:continue
        j,*path=a[key]
        val=e['calls'][j]['result']
        for field in path:val=val[field]
        a[key]=val
    put(s.run/f'{i}.request.json',dict(tool=n,args=a))
    e['requests'].append({})
    try:z=t.call(s,n,a,e)
    except ValueError as err:z={'error':str(err)}
    e['calls'].append(dict(i=i,tool=n,args=a,result=z))
    if s.locked:break
finally:
 s.close()
 e['wall_s']=time.monotonic()-start
 put(s.run/'events.json',e)
