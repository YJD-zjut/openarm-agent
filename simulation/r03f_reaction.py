"""Offline instrumentation for isolated 4102 Panda box witnesses only.
Read the existing Euler solve after mj_step. No mj_forward or controller writes.
"""
import gzip,json
import mujoco as mj
from rua_f.loads import record,channels

def attach(env,scope,path):
    m,d=scope.m,scope.d
    if (mj.__version__!='3.2.7' or m.opt.integrator!=mj.mjtIntegrator.mjINT_EULER
        or m.body(19).name!='ketchup_1_main' or m.geom_bodyid[6]!=1):
        raise ValueError('unsupported solve binding')
    roles={i:'hand' for i,k in scope.parts.items() if k in ('finger','palm')}
    roles[1]='table'
    j=int(m.body_jntadr[19])
    if m.jnt_type[j]!=mj.mjtJoint.mjJNT_FREE:raise ValueError('not free')
    z=int(m.jnt_dofadr[j])+2
    mass=float(m.body_mass[19])
    step=env.sim.step
    out=gzip.open(path,'xt',compresslevel=2)
    def observed():
        start=float(d.time)
        v=float(d.qvel[z])
        step()
        row=record(mj,m,d,{19},roles,'19',start)
        # Floor body also owns non-table geometry.
        for c in row['contacts']:
            if c['role']=='table' and 6 not in c['geom']:c['role']='other'
        u=float(d.qvel[z])
        dt=float(d.time)-start
        a=channels(row,[0,0,1])
        row.update(post_s=d.time,pre_vz=v,post_vz=u,mass_kg=mass,weight_N=-mass*m.opt.gravity[2],
                   solve_z_N=a.tolist(),passive_z_N=d.qfrc_passive[z],
                   balance_N=mass*((u-v)/dt-m.opt.gravity[2])-sum(a[:3])-d.qfrc_passive[z])
        print(json.dumps(row,separators=(',',':'),allow_nan=False),file=out)
    env.sim.step=observed
    return out
