"""Compare stored contacts with static position-stage geometry, never advance time."""
from pathlib import Path
import os,sys,json,hashlib
from collections import Counter
import numpy as np
import mujoco as mj
from model import make
from plan import contact_name,PADS

out=Path(os.environ['R04_OUTPUT'])
def edges(pairs):
    return Counter(tuple(sorted(pair)) for pair in pairs)
def adjacent(e):
    return {x for pair in e if 'block0' in pair for x in pair}-{'block0'}
def flags(e):
    return {s:f'openarm_right_{s}_finger_collision' in set().union(*e) for s in ('left','right')}
def detail(e):
    return [list(pair)+[n] for pair,n in sorted(e.items())]
def audit(root):
    names=['config.json','physics.npz','contacts.json','layout.json']
    def read(name):return json.loads((root/name).read_bytes())
    cfg=read('config.json')
    assert read('layout.json')=={'block0':18} and not cfg.get('margin11')
    m=make(cfg)
    d=mj.MjData(m)
    assert m.opt.integrator==mj.mjtIntegrator.mjINT_IMPLICITFAST
    shifts={k:[] for k in (-2,-1,0,1)}
    recorded=read('contacts.json')
    with np.load(root/'physics.npz',allow_pickle=False) as ar:
        ts,q,v,u=[ar[k] for k in ['time','qpos','qvel','ctrl']]
    assert len(ts)==len(q)==len(recorded) and np.all(np.diff(ts)>0)
    cameras={}
    for path in sorted((root/'stream').glob('*.npz')):
        names.append(str(path.relative_to(root)))
        with np.load(path,allow_pickle=False) as ar:
            body=json.loads(ar['body'].item())
        sid=body['state_id']
        assert body==cameras.setdefault(sid,body)
    at={float(t):i for i,t in enumerate(ts)}
    sensor={at[b['time_s']]:b for b in cameras.values() if b['time_s'] in at}
    changes=[]
    totals=Counter()
    for i,t in enumerate(ts):
        d.time=t
        d.qpos[:]=q[i]
        d.qvel[:]=v[i]
        d.ctrl[:]=u[i]
        mj.mj_fwdPosition(m,d)
        assert d.time==t
        prior=edges(recorded[i])
        now=edges([(contact_name(m,c.geom1),contact_name(m,c.geom2)) for c in d.contact])
        # Static qpos perturbation only. For implicitfast the position increment
        # uses the updated velocity. Other offsets are sensitivity controls,
        # not claims to recover samples at those times.
        for k,errors in shifts.items():
            d.qpos[:]=q[i]
            mj.mj_integratePos(m,d.qpos,v[i],k*m.opt.timestep)
            mj.mj_fwdPosition(m,d)
            candidate=edges([(contact_name(m,c.geom1),contact_name(m,c.geom2)) for c in d.contact])
            if candidate!=prior:
                errors.append(dict(i=i,edge=set(candidate)!=set(prior),pad=flags(candidate)!=flags(prior)))
        if i in sensor:
            b=sensor[i]
            assert np.array_equal(b['joints'],q[i,:18])
            for name,e in [('trace',prior),('position',now)]:
                totals[name+'_sensor_difference']+=int(flags(e)!=b['finger_contacts'])
        for name,e in [('trace',prior),('position',now)]:
            a=adjacent(e)
            totals[name+'_both_without_table']+=int(PADS<=a and 'front_table' not in a)
        if prior!=now:
            totals['multiplicity_or_edge']+=1
            totals['distinct_edge']+=int(set(prior)!=set(now))
            totals['pad_flags']+=int(flags(prior)!=flags(now))
            changes.append(dict(index=i,t=t,trace=detail(prior),position=detail(now)))
    return dict(run=root.name,source={n:hashlib.sha256((root/n).read_bytes()).hexdigest() for n in names},
        dt=m.opt.timestep,integrator=int(m.opt.integrator),states=len(ts),camera_states=len(cameras),
        matched=len(sensor),shifts=shifts,totals=dict(totals),changes=changes)
rows=[]
for arg in sys.argv[1:]:
    row=audit(Path(arg))
    rows.append(row)
    print({k:v for k,v in row.items() if k not in ('changes','source','shifts')},flush=True)
(out/'result.json').write_text(json.dumps(dict(mujoco=mj.__version__,rows=rows),allow_nan=False))
