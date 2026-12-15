"""Independent physical audit only. No action generation or actor access."""
from oracle13 import *
import hashlib,time
root=Path('runs')
out=Path('../../d42')
def read(p):return json.loads(p.read_text())
def slot(k):
 d=root/read(root/'YA18f'/k/'run.json')['run']
 return d,root/'cross14'/str(read(d/'config.json')['fixture14'])
for i in range(41,45):
 for src,goal in [('B','K'),('K','B')]:
    k=src+str(i);alt=goal+str(i)
    d,s=slot(k);_,dest=slot(alt)
    for f in ['states.npy','cameras.json']:assert (s/f).read_bytes()==(dest/f).read_bytes()
    a,b=[(p/'task.bddl').read_text().split('(:goal') for p in (s,dest)]
    assert a[0]==b[0] and a[1]!=b[1]
    folder=out/k;folder.mkdir()
    start=time.monotonic()
    env=OffScreenRenderEnv(bddl_file_name=str((dest/'task.bddl').resolve()),camera_heights=384,camera_widths=384,camera_depths=True)
    try:
        env.seed(101);env.reset();env.set_init_state(np.load(dest/'states.npy')[0])
        cam=read(dest/'cameras.json')['far'];idx=env.sim.model.camera_name2id('agentview')
        env.sim.model.cam_pos[idx]=cam['pos'];env.sim.model.cam_quat[idx]=cam['quat'];env.sim.model.cam_fovy[idx]=cam['fovy'];env.sim.forward()
        trace=d/'evaluation/trace.jsonl'
        residuals=[]
        with (folder/'trace.jsonl').open('x') as log:
            for n,row in enumerate(map(json.loads,trace.read_text().splitlines()),1):
                assert n==row['step'] and n<=230
                _,_,done,_=env.step(np.array(row['u']))
                state=env.get_sim_state()
                residuals.append(float(np.max(abs(state-np.array(row['state'])))))
                print(json.dumps(dict(step=n,success=bool(env.check_success()),done=bool(done),state=state.tolist(),u=row['u'])),file=log)
        info=dict(source=k,run=d.name,goal=alt,source_sha=hashlib.sha256(trace.read_bytes()).hexdigest(),steps=n,max_delta=max(residuals),mismatch=sum(x!=0 for x in residuals),seconds=time.monotonic()-start)
        (folder/'index.json').write_text(json.dumps(info))
        print(k,alt,n,max(residuals),flush=True)
    finally:env.close()
