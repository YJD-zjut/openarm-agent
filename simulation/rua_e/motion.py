"""Reproject recorded robot samples, no physics advance, no object state sent to policy."""
import sys
import json
import hashlib
from pathlib import Path
import numpy as np
from model import make,mj
from plan import TCP,fk
from rua_perception.embodied import touch_summary
from rua_perception.state import SelfWorld

def load(p):
    return json.loads(p.read_bytes())

def trajectory(root):
    cfg=load(root/'config.json')
    model=make(cfg)
    data=mj.MjData(model)
    history=SelfWorld()
    with np.load(root/'physics.npz') as z:
        t,q,v,u=(z[k] for k in ['time','qpos','qvel','ctrl'])
    contacts=load(root/'contacts.json')
    assert len(contacts)==len(t)==len(q)==len(v)==len(u)
    J=np.zeros((3,model.nv))
    body=model.body(TCP).id
    xyz=[]; velocities=[]; flags=[]
    for k,ts in enumerate(t):
        data.qpos[:]=q[k]
        data.qvel[:]=v[k]
        data.ctrl[:]=u[k]
        data.time=ts
        mj.mj_forward(model,data)
        mj.mj_jacBody(model,data,J,None,body)
        p=fk(data)[:3,3]
        vel=J@v[k]
        xyz.append(p.copy())
        velocities.append(vel.copy())
        state_id=f'{root.name}/{k}'
        pair=touch_summary(contacts[k])
        flags.append([pair['left'],pair['right']])
        history.record_body(dict(body_id='openarm_v1_sim',state_id=state_id,time_s=float(ts),
                frame='base',tcp_m=p.tolist(),velocity_m_s=vel.tolist(),
                q_right_rad=q[k,9:16].tolist(),qd_right_rad_s=v[k,9:16].tolist(),
                finger_slides_m=q[k,16:18].tolist(),contact_flags=pair,
                contact_alignment='trace sample, internal solver phase not certified'))
    views=[]
    for path in sorted(root.glob('*.body.json')):
        b=load(path)['measurement']
        sid=b['state_id']
        ts=b['time_s']
        k=int(np.argmin(abs(t-ts)))
        delta=float(t[k]-ts)
        cameras=load(root/(sid+'.json'))['frames']
        assert all(c['sim_time']==ts for c in cameras.values())
        assert b['joints']['position'][16:18]==b['finger_slides_m']
        # A camera between trace ticks is not silently paired to the nearest state.
        row=dict(snapshot=sid,sim_s=ts,nearest_minus_snapshot_s=delta,trace_pair=None)
        if abs(delta)<1e-9:
            rec=history.body(f'{root.name}/{k}')['measurement']
            np.testing.assert_allclose(rec['tcp_m'],b['tcp_m'],atol=1e-9)
            np.testing.assert_allclose(rec['velocity_m_s'],b['velocity_m_s'],atol=1e-9)
            np.testing.assert_array_equal(q[k,:18],b['joints']['position'])
            row['trace_pair']=k
        views.append(row)
    ops=[]
    for o in load(root/'operations.json'):
        a,b=o['actual_before'],o['actual_after']
        step=np.flatnonzero((t>a['sim_time'])&(t<=b['sim_time']))
        shift=np.subtract(b['tcp_pose']['T_base_tcp'],a['tcp_pose']['T_base_tcp'])[:3,3]
        ops.append(dict(id=o['attempt_id'],tool=o['tool'],status=o['status'],reason=o.get('reason'),
              measured_base_delta_m=shift.tolist(),elapsed_sim_s=b['sim_time']-a['sim_time'],
              nominal=o['intent'].get('translation_m'),frame=o['intent'].get('frame'),
              sample_count=len(step),peak_speed_m_s=float(np.linalg.norm(np.asarray(velocities)[step],axis=1).max()) if len(step) else None))
    return dict(run=root.name,samples=len(t),step_s=model.opt.timestep,
                trace_sha=hashlib.sha256((root/'physics.npz').read_bytes()).hexdigest(),
                frames=views,operations=ops,any_both_samples=int(np.all(flags,axis=1).sum()))

if __name__=='__main__':
    print(json.dumps([trajectory(Path(p)) for p in sys.argv[1:]],indent=2))
