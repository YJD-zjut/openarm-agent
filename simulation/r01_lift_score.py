"""Offline only. No control or policy calls."""
import json,numpy as np,sys
from libero.libero.envs import OffScreenRenderEnv
from pathlib import Path
from r01_effect import effect
root=Path('../../R01/lift08/release')
def audit(d,trace=None):
    task=Path('runs/cross14')/str(d['key'])/'task.bddl'
    env=OffScreenRenderEnv(bddl_file_name=str(task.resolve()),camera_heights=384,camera_widths=384,camera_depths=True)
    try:
        env.seed(101);env.reset();sim=env.sim;m=sim.model
        bodies={m.body_id2name(i):i for i in range(m.nbody) if (m.body_id2name(i) or '').endswith('_main')}
        if trace is None:trace=list(map(json.loads,(Path('runs')/d['run']/'evaluation/trace.jsonl').read_text().splitlines()))
        assert len(trace)==d['steps']
        frames=[]
        for i,t in enumerate(trace,1):
            assert t['step']==i
            sim.set_state_from_flattened(np.asarray(t['state']));sim.forward()
            contacts=[]
            for c in sim.data.contact[:sim.data.ncon]:
                contacts.append([m.body_id2name(m.geom_bodyid[g]) or 'world' for g in (c.geom1,c.geom2)])
            frames.append(dict(step=i,time=float(sim.data.time),contacts=contacts,z={n:float(sim.data.body_xpos[j,2]) for n,j in bodies.items()}))
        base=frames[9]['z']
        def score(name):
            target=name+'_1_main'
            rows=[];bad=set()
            for f in frames[9:]:
                others=set()
                for a,b in f['contacts']:
                    for g,h in [(a,b),(b,a)]:
                        if g==target:others.add(h)
                        if g.startswith(('gripper','robot')) and not h.startswith(('gripper','robot')):
                            if h!=target or not g.startswith(('gripper0_leftfinger','gripper0_rightfinger','gripper0_finger_joint')):
                                bad.add((g,h))
                for n,z in f['z'].items():
                    if n!=target and z-base[n]>=.030:bad.add(('lift',n))
                left=bool(others & {'gripper0_leftfinger','gripper0_finger_joint1_tip'})
                right=bool(others & {'gripper0_rightfinger','gripper0_finger_joint2_tip'})
                rows.append(dict(step=f['step'],time=f['time'],bilateral=left and right,
                    unsupported=not any(not n.startswith('gripper') for n in others),lift_mm=1000*(f['z'][target]-base[target])))
            verdict=effect('lift',rows,after=d.get('after',d['steps']),forbidden=bool(bad),control=d['stop']=='complete',termination=d['stop'])
            return dict(**verdict,events=sorted(bad),last=rows[-1],tail=rows[-6:])
        return dict(run=d['run'],frames=frames,official_source_final=trace[-1]['success'],strict_legacy=None,
                    scores={n:score(n) for n in ['ketchup','bbq_sauce']})
    finally:env.close()
if __name__=='__main__':
    for p in sorted(root.glob('????-?.json')):
        d=json.loads(p.read_text());r=audit(d);s=r['scores'][d['target']]
        print(p.stem,d['steps'],d['stop'],s['valid'],round(s['last']['lift_mm'],2),s['events'],flush=True)
        (root/(p.stem+'.audit.json')).write_text(json.dumps(r))
