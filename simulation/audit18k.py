"""Reload terminal physical states and check original pre-place prefix."""
from oracle13 import *
from natural18j import directory
base=Path('../../v18k')
def read(p):return json.loads(p.read_text())
def lines(p):return list(map(json.loads,p.read_text().splitlines()))
for k in ['J','J3','J4','J5']:
    path=directory(k)
    env=OffScreenRenderEnv(bddl_file_name=str((path/'task.bddl').resolve()),camera_heights=384,camera_widths=384,camera_depths=True)
    try:
        env.seed(101);env.reset()
        for f in sorted(base.glob(k+'_*/audit.json')):
            a=read(f);t=a['trace'];g=f.parent.name.split('_')[1]
            p=Path('runs')/a['run']
            slot=Path('runs')/(g+'18f')/k
            info=read(slot/'source.json');n=info['step']
            t1=lines(p/'evaluation/trace.jsonl');t0=lines(Path('runs')/info['run']/'evaluation/trace.jsonl')
            assert all(t1[i][x]==t0[i][x] for i in range(n) for x in ['u','state'])
            assert a['err']==0 and len(t1)+len(t)<=230
            out=[]
            for v in t[-5:]:
                env.set_init_state(np.asarray(v['state']))
                assert bool(env.check_success())==v['success']
                out.append([*v['basket'],*v['obj']])
            drift=max(np.linalg.norm(np.ptp(np.asarray(out).reshape(-1,2,3),axis=0),axis=1))*1000
            print('AUDIT',json.dumps(dict(cell=f.parent.name,source=p.name,prefix=n,mm=a['mm'],official=t[-1]['success'],constant=len(set(v['success'] for v in t[-5:]))==1,drift_mm=float(drift),steps=t[-1]['step'])),flush=True)
    finally:env.close()
