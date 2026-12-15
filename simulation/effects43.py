"""Privileged D043-B evaluation after workers exit. Never imported by actor."""
from oracle13 import *
base=Path('../../b43')
for d in sorted(base.glob('*/branch.json')):
 r=json.loads(d.read_text());k=r['key'];p=d.parent
 assert r['exit']==0 and 'first_difference' not in r
 cfg=json.loads((p/'config.json').read_text())
 task=Path(get_libero_path('bddl_files'))/(TASKS[k[0]]+'.bddl') if 'suite12' in cfg else Path('runs/cross14')/str(cfg['fixture14'])/'task.bddl'
 target=dict(A='akita_black_bowl',C='alphabet_soup',K='ketchup',B='bbq_sauce',U='butter')[k[0]]+'_1'
 assert target in task.read_text().split('(:goal')[-1]
 env=OffScreenRenderEnv(bddl_file_name=str(task.resolve()),camera_heights=384,camera_widths=384,camera_depths=True)
 try:
    env.seed(101);env.reset();e=env.env;m=e.sim.model
    out=[]
    for a in map(json.loads,(p/'evaluation/trace.jsonl').read_text().splitlines()):
        if a['step']<10:continue
        e.sim.set_state_from_flattened(np.array(a['state']));e.sim.forward()
        xyz={name:e.sim.data.body_xpos[i].copy() for name,i in e.obj_body_id.items()}
        if a['step']==10:start=xyz
        pairs=[]
        for c in e.sim.data.contact[:e.sim.data.ncon]:
            bodies=[m.body_id2name(m.geom_bodyid[j]) or 'world' for j in (c.geom1,c.geom2)]
            if any('gripper' in b or b.startswith(target+'_') for b in bodies):pairs.append(bodies)
        pos={name:((v-start[name])*1000).tolist() for name,v in xyz.items()}
        out.append(dict(step=a['step'],delta=pos,pairs=pairs,official=a['success']))
    (p/'effects.json').write_text(json.dumps(out))
    end=out[-5:]
    print(k,target,'target dz',round(end[-1]['delta'][target][-1],2),'official',sum(v['official'] for v in end),'end contacts',end[-1]['pairs'][:2],'peak dz',sorted([(round(max(v['delta'][name][-1] for v in out),1),name) for name in xyz],reverse=True)[:2],flush=True)
 finally:env.close()
