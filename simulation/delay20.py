"""Offline fixed-tape timing diagnostic. No transport to a robot or policy."""
import json,sys,time
from pathlib import Path
import numpy as np
from libero.libero import get_libero_path
from libero.libero.envs import OffScreenRenderEnv

def read(p):return json.loads(p.read_text())
root,out=map(Path,sys.argv[1:3])
delay=int(sys.argv[3])
assert delay in (0,20,60,120)
p=root/read(root/'FD18f/P7/run.json')['run']
ref=[json.loads(s) for s in (p/'evaluation/trace.jsonl').read_text().splitlines()]
assert len(ref)==248 and read(p/'config.json')['fixture14']==1901
scene=root/'cross14/1901'
t0=time.perf_counter()
env=OffScreenRenderEnv(bddl_file_name=str((scene/'task.bddl').resolve()),
    camera_heights=384,camera_widths=384,camera_depths=True)
try:
    env.seed(101)
    env.reset()
    env.set_init_state(np.load(scene/'states.npy',allow_pickle=False)[0])
    e=env.env
    sim=e.sim
    cam=read(scene/'cameras.json')['far']
    k=sim.model.camera_name2id('agentview')
    sim.model.cam_pos[k]=cam['pos']
    sim.model.cam_quat[k]=cam['quat']
    sim.model.cam_fovy[k]=cam['fovy']
    sim.forward()
    target='chocolate_pudding_1'
    seq=list(enumerate(ref,1))
    hold=[0.]*6+[ref[99]['u'][-1]]
    assert hold[-1]==1
    seq[100:100]=[(None,dict(u=hold))]*delay
    rows=[]
    with (out/f'trace{delay}.jsonl').open('x') as f:
        for j,(i,src) in enumerate(seq,1):
            u=np.asarray(src['u'])
            assert j<=400 and u.shape==(7,) and np.isfinite(u).all() and abs(u).max()<=1
            obs,_,done,_=env.step(u)
            state=env.get_sim_state()
            pos={n:sim.data.body_xpos[b].copy() for n,b in e.obj_body_id.items()}
            contacts=[]
            for c in sim.data.contact[:sim.data.ncon]:
                contacts.append([sim.model.body_id2name(sim.model.geom_bodyid[g]) or 'world' for g in (c.geom1,c.geom2)])
            others=[a if b.startswith(target) else b for a,b in contacts if a.startswith(target) or b.startswith(target)]
            row=dict(step=j,tape=i,t=float(sim.data.time),official=bool(env.check_success()),
                grip=any('gripper' in a for a in others),basket=any(a.startswith('basket_1') for a in others),
                xyz=pos[target].tolist(),eef=obs['robot0_eef_pos'].tolist())
            if j<=100 or not delay:
                row.update(error=float(abs(state-np.array(src['state'])).max()),match=row['official']==src['success'])
            if j==10:start=pos
            if j>=10:row['other_mm']=max(np.linalg.norm(pos[n]-start[n])*1000 for n in pos if n!=target)
            f.write(json.dumps(dict(**row,u=u.tolist(),state=state.tolist(),contacts=contacts,done=bool(done)))+'\n')
            rows.append(row)
    def relative(r):return np.subtract(r['xyz'],r['eef'])
    window=rows[99:100+delay]
    end=rows[-5:]
    print('RESULT',json.dumps(dict(delay=delay,steps=len(rows),dt=window[-1]['t']-window[0]['t'],
        err=max(r.get('error',0) for r in rows),matches=all(r.get('match',True) for r in rows),
        held_contacts=sum(r['grip'] for r in window),max_relative_mm=max(np.linalg.norm(relative(r)-relative(window[0])) for r in window)*1000,
        final=rows[-1]['official'],last5=all(r['official'] and r['basket'] and not r['grip'] for r in end),
        drift_mm=np.linalg.norm(np.ptp([r['xyz'] for r in end],axis=0))*1000,
        other_mm=max(r.get('other_mm',0) for r in rows),seconds=time.perf_counter()-t0)))
finally:env.close()
