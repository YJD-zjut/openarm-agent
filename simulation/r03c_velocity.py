"""Isolated Panda body telemetry. Only robot joint sensors enter velocity."""
import numpy as np
import mujoco as mj
from r03c import Workspace,pins,Body,sys,autonomous

class Velocity:
    def __init__(self,xml):
        m=self.m=mj.MjModel.from_xml_path(str(xml))
        self.d=mj.MjData(m)
        self.site=m.site('gripper0_grip_site').id
        for a in (m.jnt_qposadr,m.jnt_dofadr):
            if not np.array_equal(a[:7],np.arange(7)):raise ValueError('unsupported joint order')
    def sample(self,q,v):
        if any(np.shape(a)!=(7,) or not np.isfinite(a).all() for a in (q,v)):
            raise ValueError('invalid robot sensors')
        self.d.qpos[:7]=q
        mj.mj_fwdPosition(self.m,self.d)
        J=np.zeros((3,self.m.nv))
        mj.mj_jacSite(self.m,self.d,J,None,self.site)
        if np.any(J[:,7:]):raise ValueError('site depends on other joints')
        return J[:,:7]@v

class Live(Workspace):
    def current(self):
        state=super().current()
        if state['status']=='confirmed':
            if not hasattr(self,'velocity'):self.velocity=Velocity(self.arm.run/'actual.xml')
            v=self.velocity.sample(self.arm.data['arm_q'],state['measured_joint_velocity_rad_s'])
            state['grip_site_velocity_world_m_s']=v.tolist()
            state['velocity_source']='J(q) qdot at body time. Reaching pose does not imply rest. Zero arm increment does not freeze motion.'
        return state

if __name__=='__main__':
    pins()
    b=Body(dict(fixture14=3502,initial=0,r02_hand=True,r03=True,r02_family='root6'))
    try:
        s=Live(b,'conditional')
        try:autonomous(s)
        finally:s.close()
    finally:b.close()
