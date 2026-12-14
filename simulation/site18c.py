"""Development only. Historical boxes, original preview and protected calls."""
from vision18b import *
from route17c import Planned,Auto
import sys
idx=int(sys.argv[1]);assert idx in (1,2)
root=R/('site'+str(idx)+'18c')
root.mkdir()
src=read(folder(41)/'history.json')
calls=[t['function'] for m in src for t in m.get('tool_calls') or []]
a0=json.loads(calls[1]['arguments']);a0['box']={1:[215,580,305,700],2:[330,520,430,670]}[idx];calls[1]['arguments']=json.dumps(a0)
for i in [1,0,2]:
    cfg=dict(initial=0,fixture14=1800+i)
    task=Planned(root,'D'+str(i),cfg,'transfer',None)
    task.setup()
    s=Auto(cfg);row=dict(run=s.run.name,calls=[])
    try:
        for f in calls[:7]:
            n=f['name'];a=json.loads(f['arguments'])
            for k in a:
                if k=='snapshot_id':a[k]=s.snap
                if k in ['object_id','target_id']:a[k]=z['id']
                if k=='preview_id':a[k]=z['options'][0]['preview_id']
                if k=='after_operation':a[k]=s.ops
            z=task.call(s,n,a,None)
            row['calls'].append(dict(tool=n,args=a,result=z))
            if ('options' in z and not z['options']) or z.get('status') in ('interrupted','not_started'):break
    except ValueError as ex:row['failure']=str(ex)
    finally:
        s.close()
        (task.slot/'run.json').write_text(json.dumps(row))
        print(i,s.run.name,row.get('failure'),row['calls'][-1]['tool'],flush=True)
