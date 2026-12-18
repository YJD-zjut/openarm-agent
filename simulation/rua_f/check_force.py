"""FM-P0 free drop: gravity + impulse must match translational momentum."""
import mujoco as mj
import numpy as np
from rua_f.loads import record,channels


def check():
    m=mj.MjModel.from_xml_string("""<mujoco><option timestep=".001" integrator="implicitfast"/>
    <worldbody><geom type="plane" size="1 1 .01"/><body pos="0 0 .05">
    <freejoint/><geom type="box" size=".02 .02 .02" mass=".055"/></body></worldbody></mujoco>""")
    d=mj.MjData(m)
    errors=[]
    for i in range(800):
        t=d.time
        v=d.qvel[2]
        mj.mj_step(m,d)
        obj=record(mj,m,d,{1},{0:'table'},'object',t)
        ground=record(mj,m,d,{0},{1:'other'},'ground',t)
        z=channels(obj,[0,0,1])[1]
        assert z==-channels(ground,[0,0,1])[2]
        errors.append(abs(.055*(d.qvel[2]-v)-.001*(z-.055*9.81)))
        if i==0: assert not obj['contacts'] and z==0
    assert max(errors)<1e-10 and abs(z-9.81*.055)<1e-6
    print(mj.__version__,len(errors),max(errors),z)


if __name__=='__main__':
    check()
