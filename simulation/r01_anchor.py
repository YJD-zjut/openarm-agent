"""Offline matched gripper-window replay only. Not installed into the worker."""
from pathlib import Path
import hashlib,json,sys
import numpy as np
from libero.libero.envs import OffScreenRenderEnv
from limits13 import check
from servo13 import Servo

def audit(key,p,trace,start,mode):
    fixture=Path('runs/cross14')/str(json.loads((p/'config.json').read_text())['fixture14'])
    env=OffScreenRenderEnv(bddl_file_name=str((fixture/'task.bddl').resolve()),camera_heights=384,camera_widths=384,camera_depths=True)
    try:
        env.seed(101);env.reset();env.set_init_state(np.load(fixture/'states.npy')[0])
        cam=json.loads((fixture/'cameras.json').read_text())["far"]
        sim=env.sim;m=sim.model;k=m.camera_name2id("agentview")
        m.cam_pos[k]=cam["pos"];m.cam_quat[k]=cam["quat"];m.cam_fovy[k]=cam["fovy"];sim.forward()
        for t in trace[:start]:
            obs=env.step(np.array(t['u']))[0]
            np.testing.assert_array_equal(env.get_sim_state(),t['state'])
        x=obs['robot0_eef_pos'].copy()
        surface=float(np.load(p/'1.npz')['surface'])
        check(x,env.robots[0].base_pos[2],surface)
        rows=[];servo=Servo({})
        def facts():
            pairs=[]
            for c in sim.data.contact[:sim.data.ncon]:
                names=[m.body_id2name(m.geom_bodyid[g]) or 'world' for g in (c.geom1,c.geom2)]
                if any(n.startswith(('robot','gripper')) for n in names):pairs.append(names)
            return dict(z={m.body_id2name(j):float(sim.data.body_xpos[j,2]) for j in range(m.nbody)
                           if (m.body_id2name(j) or '').endswith('_main')},mm=((obs['robot0_eef_pos']-x)*1000).tolist(),contacts=pairs,
                        gap=float(np.ptp(obs['robot0_gripper_qpos'])),state=env.get_sim_state().tolist())
        initial=facts()
        for t in trace[start:start+12]:
            a=np.array(t['u'])
            assert not a[:6].any()
            if mode=='anchor':
                a[:3]=servo.propose(x-obs['robot0_eef_pos'])[1]
            obs=env.step(a)[0]
            if mode=='original':np.testing.assert_array_equal(env.get_sim_state(),t['state'])
            rows.append(dict(u=a.tolist(),**facts()))
        assert len(rows)==12
        if lift:
            end=int(np.load(p/'6.npz')['steps'])
            assert start+12<end<=230
            for t in trace[start+12:end]:
                a=np.array(t['u'])
                assert a[6]==1
                obs=env.step(a)[0]
                if mode=='original':np.testing.assert_array_equal(env.get_sim_state(),t['state'])
                rows.append(dict(u=a.tolist(),**facts()))
        print(json.dumps(dict(key=key,start=start,mode=mode,initial=initial,rows=rows)),flush=True)
    finally:env.close()

lift=sys.argv[1]=="lift"
reg={r['key']:r for r in (json.loads(l[5:]) for l in open('../../d41/paired.log') if l.startswith('MROW '))}
for key in sys.argv[2:]:
    r=reg[key];p=Path('runs')/r['run'];f=p/'evaluation/trace.jsonl'
    assert hashlib.sha256(f.read_bytes()).hexdigest()==r['trace_sha']
    trace=list(map(json.loads,f.read_text().splitlines()))
    for start in np.flatnonzero(np.diff([t['u'][6] for t in trace]))+1:
        if lift and trace[start]["u"][6]<0:continue
        for mode in ['original','anchor']:audit(key,p,trace,int(start),mode)
