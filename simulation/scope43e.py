"""Offline D041 contract tests. No policy/safety changes. One process per arm."""
from branch38 import Joined,task,Cards,attach,put,read,Path,json,sys
import cases41
k,mode=sys.argv[1:]
assert k in ['K41','K42'] and mode in ['direct','refresh','repeat','reset','fresh','fixed']
d=Path('runs')/read(Path('runs/YA18f')/k/'run.json')['run']
p=[x for x in map(json.loads,open(d/(d.name+'.jsonl'))) if x['kind']=='proposal']
t=task('QE'+str(__import__('time').time_ns())+mode,k)
t.sim_class=Joined
c=Cards(t,'CP')
attach(t,'deterministic')
cfg,tools,_,budget=t.setup()
s=Joined(cfg)
t.started(s)
print(s.run,flush=True)
e=dict(requests=[],calls=[],termination='engineering',source=d.name)
def call(n,**a):
    i=len(e['requests'])
    assert i<budget
    put(s.run/f'{i}.request.json',dict(tool=n,args=a))
    e['requests'].append({})
    try:z=t.call(s,n,a,e)
    except ValueError as err:z={'error':str(err)}
    e['calls'].append(dict(tool=n,args=a,result=z,i=i))
    print(i,n,s.state()['steps'],s.ops,s.locked,z.get('status'),z.get('error'),z.get('reason'),flush=True)
    return z
def locate(i):
    return call('locate_object',**dict(p[i]['args'],snapshot_id=s.snap))
try:
    call('get_robot_snapshot')
    key=locate(1)['preview']['options'][0]['preview_id']
    if mode=='refresh':
        snap=s.snap; initial=s.state()['steps']
        call('get_robot_snapshot')
        assert s.snap!=snap and key not in s.plans
        assert call('execute_grasp_attempt',preview_id=key,after_operation=0)['error']=='expired preview'
        assert s.ops==0 and not s.locked and s.state()['steps']==initial
        key=locate(1)['preview']['options'][0]['preview_id']
    if mode in ['repeat','reset','fresh','fixed']:
        if mode in ['fresh','fixed']:call('get_robot_snapshot')
        if mode in ['reset','fixed']:
            import cv2
            cv2.setRNGSeed(0)
        key=locate(1)['preview']['options'][0]['preview_id']
    z=call('execute_grasp_attempt',preview_id=key,after_operation=0)
    if len(p)>4 and not s.locked and s.carry is not None:
        target=locate(3)['id']
        call('place_on_support',snapshot_id=s.snap,target_id=target,after_operation=s.ops)
finally:
    put(s.run/'events.json',e)
    s.close()
