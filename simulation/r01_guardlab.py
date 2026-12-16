"""R01 isolated observer; never imported by the shared worker."""
import sys,json,time,hashlib
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation as R
from libero.libero.envs import OffScreenRenderEnv
from servo13 import Servo
from limits13 import preflight
from r01_api import resolve
ROOT=Path('../../R01')
FINGERS={'gripper0_leftfinger','gripper0_rightfinger','gripper0_finger_joint1_tip','gripper0_finger_joint2_tip'}

def classify(part,free,phase,internal):
    if internal or not part:return 'unknown'
    if part in FINGERS:
        return 'compatible' if free and phase in ('close','carry','hold') else 'unknown'
    if part=='gripper0_right_gripper' or part.startswith('robot0_'):return 'abnormal'
    return 'unknown'

def audit(key,mode):
    start=time.monotonic()
    d=json.loads((ROOT/'lift08/release'/f'{key}.json').read_text())
    p=Path('runs')/d['run'];src=Path('runs/cross14')/str(d['key'])
    tr=list(map(json.loads,(p/'evaluation/trace.jsonl').read_text().splitlines()))
    out=ROOT/'guard/release'/f'{key}-{mode}.json'
    env=OffScreenRenderEnv(bddl_file_name=str((src/'task.bddl').resolve()),camera_heights=384,camera_widths=384,camera_depths=True)
    events=[];rows=[];phase='reset';sub=0
    try:
        env.seed(101);env.reset();env.set_init_state(np.load(src/'states.npy')[0])
        s=env.sim;m=s.model;cam=json.loads((src/'cameras.json').read_text())['far']
        j=m.camera_name2id('agentview')
        m.cam_pos[j]=cam['pos'];m.cam_quat[j]=cam['quat'];m.cam_fovy[j]=cam['fovy'];s.forward()
        original=s.step
        def scan():
            for c in s.data.contact[:s.data.ncon]:
                ids=[m.geom_bodyid[g] for g in (c.geom1,c.geom2)]
                names=[m.body_id2name(i) or 'world' for i in ids]
                robot=[i for i,n in enumerate(names) if n.startswith(('robot','gripper'))]
                if not robot:continue
                i=robot[0];b=ids[1-i]
                free=bool(m.body_jntnum[b] and m.jnt_type[m.body_jntadr[b]]==0)
                v=classify(names[i],free,phase,len(robot)>1)
                events.append([len(rows)+1,sub,phase,v,names,[m.geom_id2name(g) for g in (c.geom1,c.geom2)]])
        def observe():
            nonlocal sub
            sub+=1;scan();original()
        s.step=observe
        def step(a):
            nonlocal sub,obs
            sub=0;idx=len(events)
            obs=env.step(a)[0]
            assert sub and len(rows)<230
            state=env.get_sim_state().tolist()
            if mode=='shadow' or len(rows)<(10 if mode=='retry' else 50):
                np.testing.assert_array_equal(state,tr[len(rows)]['state'])
            rows.append(dict(step=len(rows)+1,state=state,u=a.tolist(),success=bool(env.check_success()),samples=sub))
            return any(e[3]!='compatible' for e in events[idx:])
        obs=None
        end=len(tr) if mode=='shadow' else (10 if mode=='retry' else 50)
        for i,t in enumerate(tr[:end]):
            phase='reset' if i<10 else 'approach'
            if mode=='shadow' and t['u'][6]>0:phase='close'
            if step(np.array(t['u'])) and mode!='shadow':return 'prefix_stop'
        if mode=='shadow':return 'shadow'
        o=d['preview']['options'][0];x=np.array(o['contact_m']);yaw=np.float64(o['yaw_rad'])
        if mode!='retry' and mode[0] in ('1','2'):
            a=np.load(p/'1.npz');z=a['agentview_z'];T=a['agentview_T'];K=a['agentview_K']
            y,u=np.indices(z.shape);l,t,h,b=np.rint(np.array(d['box'])*384/1000).astype(int)
            H=T[2,3]+z*(T[2,0]*(u-K[0,2])/K[0,0]+T[2,1]*(y-K[1,2])/K[1,1]+T[2,2])
            roi=H[t:b,l:h];x[2]+=np.percentile(roi[np.isfinite(roi)],98 if mode[0]=='2' else 90)-d['obj']['high_m']
        if mode!='retry' and mode[1]=='1':yaw+=.20
        base=float(env.robots[0].base_pos[2]);surface=float(np.load(p/'1.npz')['surface'])
        if mode.startswith('2'): assert x[2]>o['contact_m'][2], 'inactive height intervention'
        def move(goal):
            # JSON boundary conversion only. Strict resolve remains unchanged.
            req=dict(frame='world',xyz_m=goal.tolist(),yaw_world_rad=float(yaw))
            pose=resolve(req,dict(id=str(len(rows)),status='confirmed',locked=False,base_z=base,surface=surface,eef=obs['robot0_eef_pos'].tolist()))
            servo=Servo(dict(servo='old' if mode=='retry' or phase!='descent' or mode[2]=='0' else 'near'))
            for j in range(55):
                delta=goal-obs['robot0_eef_pos']
                w=(R.from_quat(pose['quat'])*R.from_quat(obs['robot0_eef_quat']).inv()).as_rotvec()
                if np.linalg.norm(delta)<.003 and np.linalg.norm(w)<.045:return 'completed'
                if j==54:return 'residual'
                if step(np.r_[servo.propose(delta)[1],np.clip(w*3.5,-.35,.35),1 if phase=='carry' else -1]):return 'contact_stop'
        up=x+[0,0,.085]
        for phase in (['approach','descent','close','carry','hold'] if mode=='retry' else (['descent','close','carry','hold'] if mode[0]=='2' else ['descent'])):
            if phase in ('close','hold'):
                for _ in range(12):
                    if step(np.r_[np.zeros(6),1]):return 'contact_stop'
            else:
                result=move(x if phase=='descent' else up)
                if result!='completed':return result
        return 'completed'
    finally:
        s.forward();sub=-1;scan()
        out.with_suffix('.raw').write_text(json.dumps(dict(events=events,steps=len(rows),elapsed=time.monotonic()-start,goal=x.tolist() if 'x' in locals() else None)))
        if mode!='shadow':
            import gzip
            with gzip.open(out.with_suffix('.gz'),'wt') as f:json.dump(rows,f)
        env.close()

if __name__=='__main__':
    for pair in sys.argv[1:]:
        k,v=pair.split(':');path=ROOT/'guard/release'/f'{k}-{v}.json'
        with path.open('x') as f:
            status=audit(k,v);raw=path.with_suffix('.raw');d=json.loads(raw.read_text())
            d['status']=status;json.dump(d,f);raw.unlink()
            print(k,v,status,d['steps'],d['goal'],len(d['events']),next((e for e in d['events'] if e[3]!='compatible'),None),flush=True)
