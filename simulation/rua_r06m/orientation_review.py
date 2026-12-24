"""Offline seed sensitivity. No dynamics, collision check or dispatch."""
from pathlib import Path
import json, hashlib, sys
import numpy as np
import mujoco as mj
from scipy.spatial.transform import Rotation
from plan import Planner, fk, pose
from model import make

root=Path(sys.argv[1])
sha={}
def read(name):
    data=(root/name).read_bytes()
    sha[name]=hashlib.sha256(data).hexdigest()
    return json.loads(data)

m=make(read('config.json'))
d=mj.MjData(m)
planner=Planner(m)
lo,hi=m.jnt_range[9:16].T
rows=[]
for turn in (26,29):
    msg=read(str(turn)+'.request.json')['messages'][-1]
    result=json.loads(msg['content'])
    assert result['reason']=='bounded_transport_search_failed'
    g=result['placement_geometry']
    sid=result['observation_before']
    b=read(sid+'.body.json')['measurement']
    assert b['state_id']==sid
    q=b['joints']
    joints=dict(zip(q['name'],q['position'],strict=True))
    seed=np.array([joints[m.joint(i).name] for i in range(9,16)])
    d.qpos[9:16]=seed
    mj.mj_kinematics(m,d)
    T=np.array(result['body']['start_tcp'])
    assert np.max(np.abs(fk(d)-T))<1e-8
    assert np.max(np.abs(T[:3,3]-b['tcp_m']))<1e-8
    # Tilt toward the radial direction around the horizontal tangential axis.
    radial=np.array([*g['requested_xy'],0.])-np.array(g['shoulder_axis_point'])
    tangent=np.cross([0.,0.,1.],radial)
    tangent/=np.linalg.norm(tangent)
    log=read('transport-%d.json'%result['operation_number'])
    original=[a['yaw_delta_deg'] for a in log]
    assert len(original)==9 and all(a['result']=='transport_ik' for a in log)
    for tilt,yaws in [(0,original),(0,[60,-60,90,-90,120,-120,150,-150,180])]+[(t,original) for t in (-5,5,-10,10,-15,15,-25,25)]:
        for yaw in yaws:
            rot=Rotation.from_rotvec(tangent*np.deg2rad(tilt)).as_matrix()@Rotation.from_euler('z',yaw,degrees=True).as_matrix()@T[:3,:3]
            high,low=[pose([*g['requested_xy'],z],rot) for z in g['high_low_tcp_z']]
            row=dict(turn=turn,yaw=yaw,tilt=tilt,group='tilt' if tilt else ('original' if yaw in original else 'yaw'),
                     axis=tangent.tolist(),q0=seed.tolist())
            rows.append(row)
            s=seed.copy()
            for key,target in [('carry',high),('lower',low)]:
                sol=planner.ik(target,s)
                row[key]=None
                if sol is None:
                    break
                d.qpos[9:16]=sol
                mj.mj_kinematics(m,d)
                actual=fk(d)
                distance=np.linalg.norm(actual[:3,3]-target[:3,3])
                angle=Rotation.from_matrix(actual[:3,:3]@target[:3,:3].T).magnitude()
                assert np.hypot(distance,0.16*angle)<1e-4
                row[key]=dict(q=sol.tolist(),position_m=float(distance),angle_rad=float(angle))
                s=sol
summary={}
for turn in (26,29):
    for group in ('original','yaw','tilt'):
        sub=[r for r in rows if r['turn']==turn and r['group']==group]
        summary[str(turn)+'_'+group]=dict(n=len(sub),carry=sum(r['carry'] is not None for r in sub),both=sum(r.get('lower') is not None for r in sub))
print(summary,flush=True)
Path('result.json').write_text(json.dumps(dict(run=root.name,summary=summary,sha=sha,rows=rows,
    scope='Endpoint counterfactual only. Tilt changes payload orientation and possible support geometry. No clearance, support, release, load stability, collision or autonomous claim.'),indent=2))

