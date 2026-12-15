"""Replay the first preview from pre-motion source tool calls. No labels."""
from live35 import *
from pathlib import Path
def read(p):return json.loads(p.read_text())
root=Path('runs')
def control(arg):
 m,k=arg.split('/')
 d=root/read(root/(m+'18f')/k/'run.json')['run']
 events=[json.loads(x) for x in (d/(d.name+'.jsonl')).read_text().splitlines()]
 first=next((a for a in events if a['kind']=='card'),None)
 if first is None:return
 commit=next((a for a in events if a['kind']=='commit_check'),{})
 if first['preview']==commit.get('preview'):return
 t=task(sys.argv[1],k)
 cards=Cards(t,'CA')
 attach(t,'deterministic')
 cfg,*_=t.setup()
 s=t.sim_class(cfg)
 t.started(s)
 e=dict(requests=[],calls=[],termination='engineering',source=d.name)
 print(arg,s.run,flush=True)
 def call(n,a):
    i=len(e['requests'])
    put(s.run/f'{i}.request.json',dict(tool=n,args=a))
    e['requests'].append({})
    try:z=t.call(s,n,a,e)
    except ValueError as err:z={'error':str(err)}
    e['calls'].append(dict(tool=n,args=a,result=z,i=i))
    return z
 try:
    for x in events:
        if x==first and sys.argv[1]=='V1':break
        if x['kind']!='proposal':continue
        n=x['tool']
        assert n in ('get_robot_snapshot','get_robot_state','locate_object','prepare_grasp_preview'),n
        a=x['args'].copy()
        if 'snapshot_id' in a:
            assert a['snapshot_id']==first['snapshot']
            a['snapshot_id']=s.snap
        if n=='prepare_grasp_preview':a['object_id']=z['id']
        z=call(n,a)
    key=z['preview']['options'][0]['preview_id']
    oid=z['id']
    _,info=render(s,first['cam'],oid,key,'CA')
    if sys.argv[1]=='V1': assert info==dict(first['meta'],mode='CA')
    else:
        orig=read(d/'events.json')['calls'][-1]['result']
        for v in ['contact_m','width_m','yaw_rad','mode']:assert z['preview']['options'][0][v]==orig['preview']['options'][0][v]
        assert (s.run/(oid+'.png')).read_bytes()==(d/(orig['id']+'.png')).read_bytes()
    assert s.ops==0
    r=call('execute_grasp_attempt',dict(preview_id=key,after_operation=0))
    assert 'after' in r,r
 finally:
    put(s.run/'events.json',e)
    s.close()
 print(sys.argv[1]+'/'+k,flush=True)
assert sys.argv[1] in ('V1','V2')
control('FI/U3')
