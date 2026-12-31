"""Offline instrumentation for isolated 4102 Panda box witnesses only.
Read the existing Euler solve after mj_step. No mj_forward or controller writes.
"""
import gzip,json,os
from contextlib import ExitStack
import mujoco as mj
from rua_f.loads import record,channels

def attach(env,scope,path):
    m,d=scope.m,scope.d
    if (mj.__version__!='3.2.7' or m.opt.integrator!=mj.mjtIntegrator.mjINT_EULER
        or m.body(19).name!='ketchup_1_main' or m.geom_bodyid[6]!=1):
        raise ValueError('unsupported solve binding')
    roles={i:'hand' for i,k in scope.parts.items() if k in ('finger','palm')}
    roles[1]='table'
    if os.environ.get("EVORUA_R08F_LOADS") == "by-slot":
        from r03e_boxes import SLOTS
        bodies=tuple(m.body(name).id for name in SLOTS)
    else:
        bodies=(19,)
    if bodies[0]!=19 or len(set(bodies))!=len(bodies):
        raise ValueError('ambiguous solve binding')
    with ExitStack() as files:
        observers=[]
        for body in bodies:
            file=path if body==19 else path.with_name(f"loads-{body}.jsonl.gz")
            dest=files.enter_context(gzip.open(file,'xt',compresslevel=2))
            observers.append(_observer(m,d,body,roles,dest))
        step=env.sim.step
        def observed():
            start=float(d.time)
            before=[float(d.qvel[z]) for z,_ in observers]
            step()
            for (_,write),v in zip(observers,before):
                write(start,v)
        env.sim.step=observed
        return files.pop_all()


def _observer(m,d,body,roles,out):
    j=int(m.body_jntadr[body])
    if m.jnt_type[j]!=mj.mjtJoint.mjJNT_FREE:raise ValueError('not free')
    z=int(m.jnt_dofadr[j])+2
    mass=float(m.body_mass[body])
    def write(start,v):
        row=record(mj,m,d,{body},roles,str(body),start)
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
    return z,write
