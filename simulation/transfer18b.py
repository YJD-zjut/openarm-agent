"""Development only. Historical boxes, original preview and protected calls."""
from vision18b import *
from route17c import Planned,Auto
root=R/'transfer18b'
root.mkdir()
src=read(folder(41)/'history.json')
calls=[t['function'] for m in src for t in m.get('tool_calls') or []]
for i in [4,15,28,41]:
    cfg=dict(initial=i,suite12='D')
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
