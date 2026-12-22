"""Read-only FK recomputation from archived measured arm joints; no simulation steps."""
import hashlib
import json
import os
import sys
from pathlib import Path
import mujoco as mj
import numpy as np
from scipy.spatial.transform import Rotation
from model import make


def main():
    reports=[]
    for name in sys.argv[1:]:
        root=Path(name)
        config=root/'config.json'
        model=make(json.loads(config.read_text()))
        data=mj.MjData(model)
        rows=[]
        for path in sorted(root.glob('*.body.json')):
            raw=path.read_bytes()
            b=json.loads(raw)['measurement']
            assert b['state_id']==path.name.split('.')[0]
            joints=b['joints']
            assert len(joints['name'])==len(joints['position'])==18
            data.qpos[:]=model.qpos0
            for joint,value in zip(joints['name'],joints['position']):
                j=model.joint(joint)
                assert model.jnt_type[j.id] in (mj.mjtJoint.mjJNT_HINGE,mj.mjtJoint.mjJNT_SLIDE)
                data.qpos[model.jnt_qposadr[j.id]]=value
            # Kinematics only: no integration, dynamics, controls or restoring a session.
            mj.mj_kinematics(model,data)
            tcp=data.body('openarm_right_hand_tcp')
            error=float(np.linalg.norm(tcp.xpos-np.asarray(b['tcp_m'])))
            rotation=Rotation.from_matrix(tcp.xmat.reshape(3,3)).inv()*Rotation.from_quat(b['quat_xyzw'])
            angle=float(rotation.magnitude())
            rows.append(dict(state_id=b['state_id'],time_s=b['time_s'],position_difference_m=error,
                             angle_difference_rad=angle,source_sha256=hashlib.sha256(raw).hexdigest()))
        assert rows,'No original body records'
        reports.append(dict(run=root.name,config_sha256=hashlib.sha256(config.read_bytes()).hexdigest(),
                            snapshots=rows,max_position_difference_m=max(r['position_difference_m'] for r in rows),
                            max_angle_difference_rad=max(r['angle_difference_rad'] for r in rows)))
    result=dict(reports=reports,physics_steps=0,model_requests=0,
                scope='Independent robot kinematics from original measured joint names/positions and unchanged robot source. Object geometry/contacts and camera rendering are not reconstructed. Matching recorded FK to its joints does not independently establish camera capture or contact timing; mismatch alone does not establish task failure.')
    Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(result,indent=2))
    print(json.dumps([{k:v for k,v in r.items() if k!='snapshots'} for r in reports],indent=2))


if __name__=='__main__':main()
