"""R01-01 offline deterministic replay. Never imported by policy."""
from pathlib import Path as P
import hashlib,json,time
import numpy as np
from libero.libero.envs import OffScreenRenderEnv
out=P('../../R01/release')
def read(f):return json.loads(f.read_text())
reg={r['key']:r for r in (json.loads(l[5:]) for l in open('../../d41/paired.log') if l.startswith('MROW '))}
with (out/'replay.jsonl').open('x') as report:
 for idx,k in enumerate(('B44','B44','K41','B42','K43','K42','K44')):
    start=time.monotonic()
    r=reg[k]; p=P('runs')/r['run']
    f=p/'evaluation/trace.jsonl'
    assert hashlib.sha256(f.read_bytes()).hexdigest()==r['trace_sha']
    src=P('runs/cross14')/str(read(p/'config.json')['fixture14'])
    rows=[json.loads(l) for l in f.read_text().splitlines()]
    assert len(rows)==r['steps']<=230
    env=OffScreenRenderEnv(bddl_file_name=str((src/'task.bddl').resolve()),camera_widths=384,camera_heights=384,camera_depths=True)
    try:
        env.seed(101);env.reset();env.set_init_state(np.load(src/'states.npy')[0])
        cam=read(src/'cameras.json')['far'];m=env.sim.model;j=m.camera_name2id('agentview')
        m.cam_pos[j]=cam['pos'];m.cam_quat[j]=cam['quat'];m.cam_fovy[j]=cam['fovy'];env.sim.forward()
        delta=[];bad=[];dig=hashlib.sha256()
        for t in rows:
            env.step(np.array(t['u']))
            x=np.asarray(env.get_sim_state(),dtype='<f8')
            dig.update(x.tobytes())
            delta.append(float(np.max(np.abs(x-t['state']))))
            if bool(env.check_success())!=t['success']:bad.append(t['step'])
        h=dig.hexdigest()
        print(json.dumps(dict(key=k,index=idx,input=r['trace_sha'],steps=len(rows),state_digest=h,max_abs=max(delta),first=next((i+1 for i,v in enumerate(delta) if v),None),predicate_mismatch=bad,seconds=time.monotonic()-start)),file=report,flush=True)
        assert not bad and np.isfinite(delta).all()
        if idx==0:cal=h
        if idx==1:assert h==cal
    finally:env.close()
