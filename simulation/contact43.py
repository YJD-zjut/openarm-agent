"""D043-A: independent evaluation. Restore states only. No action API."""
from oracle13 import *
from scipy.spatial.transform import Rotation as R
import hashlib
def read(p): return json.loads(p.read_text())
for k in ('K42','K44','K41','B42','B44'):
    root=Path('runs')
    d=root/read(root/'YA18f'/k/'run.json')['run']
    s=root/'cross14'/str(read(d/'config.json')['fixture14'])
    ev=read(d/'events.json')
    pid=next(v['preview'] for v in map(json.loads,(d/(d.name+'.jsonl')).read_text().splitlines()) if v['kind']=='commit_check')
    o=next(o for c in ev['calls'] for o in c['result'].get('preview',{}).get('options',[]) if o['preview_id']==pid)
    x=np.array(o['contact_m']);q=R.from_euler('ZX',[o['yaw_rad'],np.pi])
    env=OffScreenRenderEnv(bddl_file_name=str((s/'task.bddl').resolve()),camera_heights=384,camera_widths=384,camera_depths=True)
    try:
        env.seed(101);env.reset()
        m=env.sim.model;data=env.sim.data
        tr=list(map(json.loads,(d/'evaluation/trace.jsonl').read_text().splitlines()))
        key=('ketchup' if k[0]=='K' else 'bbq_sauce')+'_1'
        ix=env.env.obj_body_id[key]
        fs=sorted((int(p.stem),p) for p in d.glob('*.npz') if p.stem.isdecimal())
        seg=[]
        for i,p in fs:
            with np.load(p) as a:
                if a['history'].size:seg.append((int(a['steps']),a['history'],np.r_[a['eef'],a['quat']],str(a['error'])))
        assert len(seg)>=2
        end,h,final,err=seg[1]
        start=seg[0][0];h=np.vstack([h[:end-start],final]);assert len(h)==1+end-start
        dy=x-h[:,:3];dw=(q*R.from_quat(h[:,3:]).inv()).as_rotvec()
        u=np.array([r['u'] for r in tr[start:end]])
        assert np.max(abs(u[:,:3]-np.clip(38*dy[:-1],-.53,.53)))<1e-6 and np.max(abs(u[:,3:6]-np.clip(3.5*dw[:-1],-.35,.35)))<1e-6
        for n in [10]+list(range(start,end+1)):
            env.sim.set_state_from_flattened(np.array(tr[n-1]['state']));env.sim.forward()
            pos=data.body_xpos[ix].copy();ori=data.body_xquat[ix].copy()
            if n==10:base=pos;continue
            pairs=[]
            for c in data.contact[:data.ncon]:
                names=[m.body_id2name(m.geom_bodyid[g]) or 'world' for g in (c.geom1,c.geom2)]
                if any('gripper' in a for a in names):
                    pairs.append([names,[int(c.geom1),int(c.geom2)],c.pos.tolist(),float(c.dist)])
            j=n-start
            r=dict(k=k,run=d.name,preview=pid,step=n,start=start,end=end,error=err,target=x.tolist(),eef=h[j].tolist(),xyz_mm=(1000*dy[j]).tolist(),mm=float(1000*np.linalg.norm(dy[j])),rad=float(np.linalg.norm(dw[j])),object_m=pos.tolist(),object_q=ori.tolist(),delta_mm=((pos-base)*1000).tolist(),pairs=pairs,command=tr[n-1]['u'],time=tr[n-1]['state'][0])
            print('C43',json.dumps(r),flush=True)
    finally:env.close()
