"""Post-run reconstruction only. No physics stepping and no grade mutation."""
from pathlib import Path
import sys,json,gzip
import numpy as np
from model import make,mj
from plan import PADS
from rua_f.loads import channels


def analyse(p):
    p=Path(p)
    read=lambda k: json.loads((p/(k+'.json')).read_text())
    target=read('layers')['physical']['target']['block']
    m=make(read('config'))
    d=mj.MjData(m)
    with gzip.open(p/'solve.jsonl.gz') as f:
        rows=[r for r in map(json.loads,f) if r['target']==target]
    t=np.array([r['solve_s'] for r in rows])
    if not np.allclose(t,np.arange(len(t))*.001,rtol=0,atol=1e-8) or any(r['run']!=p.name for r in rows):
        raise ValueError('coverage')
    raw=np.array([channels(x,[0,0,1]) for x in rows])
    filt=raw.copy()
    for i in range(1,len(raw)):
        filt[i]=filt[i-1]+(raw[i]-filt[i-1])/11  # offline, tau 10 ms
    xyz=np.array([x['xyz_m'] for x in rows])
    np.savez_compressed(p/'force.npz',t=t,raw=raw,filtered=filt,xyz=xyz)
    residual=max(abs(x['net_z_residual_N']) for x in rows)
    out=dict(run=p.name,block=target,n=len(t),max_balance_error_N=residual,stages={})
    h=np.array([any(c['role']=='hand' for c in r['contacts']) for r in rows])
    for s in dict.fromkeys(x['stage'] for x in rows):
        ix=np.flatnonzero([x['stage']==s for x in rows])
        seg=raw[ix]
        out['stages'][s]=dict(count=len(ix),start_s=t[ix[0]],end_s=t[ix[-1]],
            hand_samples=int(h[ix].sum()),hand_table_other_z_and_squeeze_end_N=seg[-1].tolist(),
            peak_squeeze_N=seg[:,3].max(),peak_filtered_squeeze_N=filt[ix,3].max(),
            peak_table_N=seg[:,1].max(),peak_hand_up_N=seg[:,0].max(),
            max_shift_mm=1000*np.linalg.norm(xyz[ix]-xyz[ix[0]],axis=1).max())
    stages=read('stages')
    exit_segments=[s for s in stages if s['label'].startswith('withdraw')]
    if exit_segments:
        start=exit_segments[0]['initial_time']
        trace=np.load(p/'physics.npz')
        samples=[]
        for i in np.where(trace['time']>=start)[0]:
            d.qpos[:]=trace['qpos'][i]
            mj.mj_fwdPosition(m,d)
            for finger in sorted(PADS):
                # Same separating axes as rua_e.withdraw, not a distance oracle.
                box=m.geom(target).id
                g=m.geom(finger).id
                mesh=m.geom_dataid[g]
                start_v=m.mesh_vertadr[mesh]
                vertices=m.mesh_vert[start_v:start_v+m.mesh_vertnum[mesh]].astype(float)
                delta=vertices@d.geom_xmat[g].reshape(3,3).T+d.geom_xpos[g]-d.geom_xpos[box]
                proj=delta@d.geom_xmat[box].reshape(3,3)
                gap=max(np.maximum(proj.min(0),-proj.max(0))-m.geom_size[box])
                samples.append((float(gap*1000),finger,float(trace['time'][i])))
        if samples:
            out['min_sampled_axis_bound_mm_finger_s']=min(samples)
        out['withdraw_shift_mm']=1000*np.linalg.norm(xyz[t>=start]-xyz[t>=start][0],axis=1).max()
    return out


if __name__=='__main__':
    for p in sys.argv[1:]:
        r=analyse(p)
        (Path(p)/'profile.json').write_text(json.dumps(r,indent=2,allow_nan=False))
        print(p,r['n'],r['max_balance_error_N'],r.get('min_sampled_axis_bound_mm_finger_s'),r.get('withdraw_shift_mm'))
