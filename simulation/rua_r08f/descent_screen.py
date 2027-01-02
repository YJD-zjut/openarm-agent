"""Isolated robot-only controller screen. No object, target label or contact signal."""
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
import json,math
import numpy as np
from scipy.spatial.transform import Rotation as R
from r01_b3 import backend, MjSim
from r02_motion_criteria import reached
from r03d_support import pace
from robosuite.models.robots.manipulators.panda_robot import Panda
from robosuite.controllers import osc
from robosuite.utils import control_utils
from servo13 import Servo
from .descent_pair import sealed,run_dir,check,lines,TRACE
from .free_osc import body
from .ora_transit import Transfer


def simulate(raw,q,dq,cmd,*,full,line):
    m=body(raw)
    sim=MjSim(m)
    sim.data.qpos[:]=q
    sim.data.qvel[:]=dq
    sim.forward()
    ctrl=backend(sim,'OSC_POSE')
    ctrl.update_initial_joints(Panda.init_qpos.fget(None))
    check(ctrl.uncoupling is True,'unexpected original OSC')
    ctrl.uncoupling=not full
    tcp=sim.model.site_name2id('gripper0_grip_site')
    wrist=sim.model.body_name2id('robot0_right_hand')
    target=np.array(cmd['xyz'])
    rot=R.from_quat(cmd['quat'])
    def state():
        return dict(eef=sim.data.site_xpos[tcp].copy(),
                    quat=np.roll(sim.data.body_xquat[wrist],-1))
    start=state()
    servo=Servo({})
    track=Transfer(ctrl,start,cmd,.05,descent=True) if line else None
    jaw=np.array([m.actuator_ctrlrange[7,1],m.actuator_ctrlrange[8,0]])
    clips=0
    xyz=[]
    peak=0.
    for j in range(55):
        s=state()
        delta=target-s['eef']
        w=(rot*R.from_quat(s['quat']).inv()).as_rotvec()
        xyz.append(s['eef'])
        if j==54 or reached(delta,w):
            break
        if track:
            u=track.at(j,s)
        else:
            _,u=servo.propose(delta)
            u=np.r_[pace(u),np.clip(3.5*w,-.35,.35)]
        check(abs(u[:3]).max()<=.24000001 and abs(u[3:]).max()<=.35000001,'control range')
        for sub in range(25):
            sim.forward()
            if not sub:ctrl.set_goal(u)
            effort=ctrl.run_controller()
            clipped=ctrl.clip_torques(effort)
            clips+=int(np.any(effort!=clipped))
            peak=max(peak,float(np.max(abs(effort)/m.actuator_ctrlrange[:7,1])))
            sim.data.ctrl[:7]=clipped
            sim.data.ctrl[7:]=jaw
            sim.step()
    return dict(full_matrix=full,ora=line,reached=reached(delta,w),steps=j,
                initial=xyz[0].tolist(),end=xyz[-1].tolist(),position_mm=float(np.linalg.norm(delta))*1000,
                angle_rad=float(np.linalg.norm(w)),peak_ratio=peak,clipped_substeps=clips,
                max_xy_mm=max(math.dist(x[:2],target[:2]) for x in xyz)*1000)


def run(tag):
    p=run_dir('SF'+tag)
    fixed=sealed(p,Path('rua_r08f/F'+tag))
    raw=fixed('source.xml').read_bytes()
    trace=lines(fixed(TRACE))
    ops=lines(fixed('control/audit.jsonl'))
    check(all(x['receipt']['status']=='segment_finished' for x in ops[1:]),'known only')
    rows=[]
    for o in ops:
        if not (o['cmd'] or {}).get('until_support'):continue
        z=trace[o['start']-1]
        check(z['step']==o['start'] and len(z['state'])==110,'trace vector')
        q=z['state'][1:10]
        dq=z['state'][59:68]
        rows.append(dict(source=tag,start=o['start'],command=o['cmd'],arm=q,dq=dq,tests=[
            simulate(raw,q,dq,o['cmd'],full=f,line=l)
            for f in (False,True) for l in (False,True)]))
    return rows


if __name__=='__main__':
    files={Path(mod.__file__).name:sha256(Path(mod.__file__).read_bytes()).hexdigest()
           for mod in (osc,control_utils)}
    rows=run('266')+run('270')
    check(len(rows)==4,'all descent inputs')
    print(json.dumps(dict(robosuite=version('robosuite'),installed=files,conditions=rows,
        scope='Robot only. Initial arm q,dq from post-step state. No object, scene, support or physical success.'),
        allow_nan=False,indent=1))
