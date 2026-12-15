"""D043-C independent branch outcome audit; never used for action choice."""
from oracle13 import *
import hashlib,sys,re,time
root=Path('../../c43')
def read(p):return json.loads(p.read_text())
def rows(p):return list(map(json.loads,p.read_text().splitlines()))
def audit(env,d,src,target,r):
    e=env.env;m=e.sim.model
    tr=rows(d/'evaluation/trace.jsonl')
    assert tr[:230]==rows(src/'evaluation/trace.jsonl') and 230<=len(tr)<=280
    act=[c['result'] for c in read(src/'events.json')['calls'] if c['tool']=='execute_grasp_attempt' and 'after' in c['result']]
    place=r['phase']!='grasp'
    b=act[-1]['after']['steps'] if place else len(tr)
    data=[]
    for v in tr[9:]:
        e.sim.set_state_from_flattened(np.array(v['state']));e.sim.forward()
        xyz={n:e.sim.data.body_xpos[j].copy() for n,j in e.obj_body_id.items()}
        if not data:start=xyz
        pairs=[]
        for c in e.sim.data.contact[:e.sim.data.ncon]:
            names=[m.body_id2name(m.geom_bodyid[g]) or 'world' for g in (c.geom1,c.geom2)]
            if any(n.startswith(target+'_') or 'gripper' in n for n in names):pairs.append(names)
        linked={n for pair in pairs if any(a.startswith(target+'_') for a in pair) for n in pair if not n.startswith(target+'_')}
        heights={n:float(1000*(xyz[n]-start[n])[2]) for n in xyz}
        data.append(dict(step=v['step'],z=heights,links=sorted(linked),jaw=any('gripper' in n for n in linked),basket=any(n.startswith('basket_1') for n in linked),official=v['success'],xyz=xyz[target].tolist()+xyz.get('basket_1',np.zeros(3)).tolist(),delta={n:float(np.linalg.norm(xyz[n]-start[n])*1000) for n in xyz}))
    (d/'effects.json').write_text(json.dumps(data))
    last=data[-5:];lift=data[b-14:b-9]
    assert lift[-1]['step']==b
    end=r['receipts'][-1]
    held=bool((act[-1]['status']=='motion_completed' if place else r['completed']) and all(z['jaw'] and z['z'][target]>50 and 'floor' not in z['links'] for z in lift) and max(h for z in data[:b-9] for n,h in z['z'].items() if n!=target)<10)
    drift=float(np.linalg.norm(np.ptp([z['xyz'] for z in last],axis=0).reshape(2,3),axis=1).max()*1000)
    clear=(end['xyz'][2]-last[-1]['xyz'][2])*1000
    placed=bool(place and held and r['completed'] and drift<3 and any(v['u'][-1]<0 for v in tr[r['start']:]) and clear>80 and end['gap']>.07 and all(z['basket'] and not z['jaw'] and z['official'] for z in last))
    return dict(run=r['run'],sha=r['trace_sha'],layout=r['refs'][0].split('/')[-1],target=target,phase=r['phase'],lift=held,placed=placed,official230=tr[229]['success'],official=tr[-1]['success'],n=len(tr),complete=r['completed'],err=end['err'],drift=drift,clear=clear,final_z=last[-1]['z'][target],other_max_mm=max(x for z in data for n,x in z['delta'].items() if n!=target),wall_start_step=r['start'])
env=None;old=None
try:
 for x in rows(Path('../../audit43/release/budget.jsonl')):
    k=x['run'][:8];d=next((p for p in [root/'retry'/k,root/k] if (p/'branch.json').exists() and read(p/'branch.json')['matched']==230),None)
    if not d:print('UNMATCHED',k,flush=True);continue
    r=read(d/'branch.json');cfg=read(d/'config.json')
    src=Path('../../..')/r['refs'][0].split('runs/')[0]/'runs'/r['run']
    task=src.parent/'cross14'/str(cfg['fixture14'])/'task.bddl' if 'fixture14' in cfg else Path(get_libero_path('bddl_files'))/(TASKS[cfg['suite12']]+'.bddl')
    target=re.search(r'\((?:On|In) (\w+)',task.read_text().split('(:goal')[-1])[1]
    if old!=task:
        if env:env.close()
        env=OffScreenRenderEnv(bddl_file_name=str(task.resolve()),camera_heights=384,camera_widths=384,camera_depths=True)
        env.seed(101);env.reset();old=task
    print('S43',json.dumps(audit(env,d,src,target,r)),flush=True)
finally:
 if env:env.close()
