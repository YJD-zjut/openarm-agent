"""Post-run diagnostic; env state used only by independent scorer."""
from oracle13 import *
import hashlib
root=Path('../../d43p')
def read(p):return json.loads(p.read_bytes())
def rows(p):return list(map(json.loads,p.read_text().splitlines()))
def sha(b):return hashlib.sha256(b).hexdigest()
def score(env,r,target):
    p=Path('runs')/r['run'];d=Path('runs')/r['src']
    tr=p/'evaluation/trace.jsonl';t=rows(tr);b=r['result']['after']['steps']
    assert len(t)>=b and b<=230;t=t[:b]
    if r['kind']=='base' and not r['j']:assert t==rows(d/'evaluation/trace.jsonl')[:b]
    e=env.env;sim=e.sim;m=sim.model
    obs=[]
    for v in t[9:]:
        sim.set_state_from_flattened(np.array(v['state']));sim.forward()
        xyz={n:sim.data.body_xpos[i].copy() for n,i in e.obj_body_id.items()}
        if not obs:start=xyz
        pair=[]
        for c in sim.data.contact[:sim.data.ncon]:
            a=[m.body_id2name(m.geom_bodyid[i]) or 'world' for i in (c.geom1,c.geom2)]
            if any(n.startswith(target+'_') or 'gripper' in n for n in a):pair.append(a)
        links={s for a in pair if any(n.startswith(target+'_') for n in a) for s in a if not s.startswith(target+'_')}
        obs.append(dict(jaw=any('gripper' in n for n in links),floor='floor' in links,z={n:float((x-start[n])[2]*1000) for n,x in xyz.items()},others=max(float(np.linalg.norm(x-start[n])*1000) for n,x in xyz.items() if n!=target),pairs=pair))
    other=max(h for z in obs for n,h in z['z'].items() if n!=target)
    ok=r['result']['status']=='motion_completed' and all(z['jaw'] and z['z'][target]>50 and not z['floor'] for z in obs[-5:]) and other<10
    return dict(**r,target=target,trace_sha=sha(tr.read_bytes()),lift=ok,other_max=other,displacement=max(z['others'] for z in obs),z=obs[-1]['z'][target],jaw5=sum(z['jaw'] for z in obs[-5:]),last_pairs=obs[-1]['pairs'],steps=b)
for f in sorted(Path('../../e43').glob('K4*')):
    p=Path('runs')/next(Path(l.strip()).name for l in f.read_text().splitlines() if l.startswith('/home/'))
    e=read(p/'events.json');d=Path('runs')/e['source']
    tr=rows(p/'evaluation/trace.jsonl')
    ref=rows(d/'evaluation/trace.jsonl')
    out=dict(case=f.name,run=p.name,src=d.name,steps=len(tr),same=tr==ref,first_diff=next((i+1 for i,(a,b) in enumerate(zip(tr,ref)) if a!=b),None),end=tr[-1]['success'])
    moves=[v['result'] for v in e['calls'] if v['tool']=='execute_grasp_attempt' and 'after' in v['result']]
    if moves:
        scene=Path('runs/cross14')/str(read(d/'config.json')['fixture14'])/'task.bddl'
        env=OffScreenRenderEnv(bddl_file_name=str(scene.resolve()),camera_heights=384,camera_widths=384,camera_depths=True)
        try:
            env.seed(101);env.reset()
            out.update(score(env,dict(run=p.name,src=d.name,kind='test',result=moves[0]),'ketchup_1'))
        finally:env.close()
    print('AUD',json.dumps(out),flush=True)
