"""Post-hoc D2 terminal opportunity: no model; unchanged physical limits."""
from trial18c import *
from route17c import Auto
from stats17b import R,read
src=R/read(R/'A18c/D2/run.json')['run']
h=read(src/'history.json')
t={x['id']:x['function'] for m in h for x in m.get('tool_calls') or []}
root=R/'extra18c';root.mkdir()
cfg=dict(initial=0,fixture14=1802)
task=Planned(root,'D2',cfg,'forced',None);task.setup()
s=Auto(cfg);ids={};row=dict(run=s.run.name,calls=[])
try:
    for c in read(src/'events.json')['calls']:
        n=c['tool'];old=c['result']
        a=json.loads(t[c['id']]['arguments'])
        for k in a:
            if k.endswith('_id'):a[k]=ids.get(a[k],a[k])
        try:z=task.call(s,n,a,None)
        except (KeyError,ValueError) as ex:
            if 'error' not in old:raise
            z={'error':str(ex)}
        row['calls'].append(dict(tool=n,args=a,result=z))
        for k in ('id','snapshot_id'):
            if k in old:ids[old[k]]=z[k]
        for x,y in zip(old.get('options',[]),z.get('options',[]),strict=True):ids[x['preview_id']]=y['preview_id']
    a=dict(snapshot_id=s.snap,target_id=z['id'],after_operation=s.ops)
    z=task.call(s,'place_on_support',a,None)
    row['calls'].append(dict(tool='place_on_support',args=a,result=z))
finally:
    s.close()
    (task.slot/'run.json').write_text(json.dumps(row))
    (task.slot/'source.json').write_text(json.dumps(dict(run=src.name,step=97)))
