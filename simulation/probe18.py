"""Post hoc diagnostic: replay original D4 boxes through last measurement.
Use first preview only for last box; no access to evaluation state."""
from stats17b import *
from route17c import Auto
p=R/read(R/'V18/D4/run.json')['run']
s=Auto(dict(initial=4,suite12='D'))
res=dict(run=s.run.name,rows=[])
try:
    for m in read(p/'history.json'):
        for t in m.get('tool_calls') or []:
            f=t['function']
            if f['name']=='get_robot_snapshot':s.observe()
            if f['name']!='locate_object':continue
            a=json.loads(f['arguments'])
            a['snapshot_id']=s.snap
            try:
                obj=s.measure(**a)
                opts=s.preview(obj['id'])['options']
                res['rows'].append(dict(**obj,choices=len(opts),box=a['box']))
            except ValueError as ex:
                opts=[]
                res['rows'].append(dict(error=str(ex)))
    if opts:
        s.grasp(opts[0]['preview_id'])
        res['motion_completed']=True
except ValueError as ex:res['error']=str(ex)
finally:
    res['state']=s.state()
    s.close()
    with open('runs/probe18.json','x') as f:json.dump(res,f)
