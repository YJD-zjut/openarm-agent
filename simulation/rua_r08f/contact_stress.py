"""F232. Isolated negative controls against solved contact, never a live policy."""
from io import BytesIO
import json
from pathlib import Path
import os
from types import SimpleNamespace as NS

import numpy as np
from model import make,mj,axes
from plan import fk,collisions
from rua_f.loads import record,channels
from .gap_audit import records
from .retreat_probe import source_for
from .brush_probe import reference
from .release_contact import PostRelease


def probe(tag,kind):
    head,p,get=records(tag)
    src,_,_,cfg,term=source_for(tag)
    assert term=='safety_stop' and not head['controller_isolated']
    m=make(cfg)
    d=mj.MjData(m)
    stages=json.loads(get('stages.json'))
    i=next(j for j,s in enumerate(stages) if s['label']=='withdraw_vertical')
    st=stages[i]
    assert stages[i-1]['label']=='release'
    with np.load(BytesIO(get('physics.npz')),allow_pickle=False) as ar:
        j=int(np.sum(ar['time']<=st['initial_time']+1e-9))-1
        d.time=ar['time'][j]
        for k in ('qpos','qvel','ctrl'):
            getattr(d,k)[:]=ar[k][j]
    for _ in range(src['advance']):
        mj.mj_step(m,d)
    mj.mj_forward(m,d)
    assert abs(d.time-st['initial_time'])<1e-8
    before=fk(d)
    assert np.max(abs(before-st['initial_tcp']))<1e-7
    s=NS(m=m,d=d,ops=[dict(tool='place_on_support',attempt_id='diagnostic-'+tag+'-'+kind)],
         layout=json.loads(get('layout.json')),stages=stages[:i],locked=False,
         planner=NS(allowed=None,payload=None))
    gate=PostRelease(s,'block0')
    assert gate.valid
    s.stages.append(st)
    b=m.body('object0')
    weight=-float(b.mass[0])*m.opt.gravity[2]
    ids={m.geom(n).bodyid[0]:'hand' for n in
         ('openarm_right_left_finger_collision','openarm_right_right_finger_collision')}
    ids[m.geom('front_table').bodyid[0]]='table'
    steps=round(m.geom('block0').solref[0]/m.opt.timestep)
    push={'rest':np.zeros(3),'lift':2*axes[:,2],'in':4*before[:3,1],
          'out':-4*before[:3,1],'light':.25*axes[:,0]}[kind]*weight
    first=None
    n=0
    seq=[]
    cmds=reference(m,src,before,'original')
    start=d.time
    for j in range(len(cmds)+450):
        if j<len(cmds):
            d.ctrl[8:15]=cmds[j]
        active=first is not None and 0<j-first<=steps and kind!='rest'
        if active:
            d.xfrc_applied[b.id,:3]=push
            n+=1
        pre=d.time
        mj.mj_step(m,d)
        d.xfrc_applied[b.id,:3]=0.
        bad=collisions(m,d)
        current=record(mj,m,d,{b.id},ids,'block0',pre)
        f=channels(current,[0,0,1])
        if bad and first is None:
            first=j
            assert abs(d.time-head['cost']['sim_s'])<1e-7
        stop=gate.stop(s,bad)
        if first is not None:
            seq.append(dict(t=pre,external=active,stop=stop,hit=bool(bad),hand_z_N=f[0],
                       support_z_N=f[1],squeeze_N=f[3],qpos=d.qpos[gate.q:gate.q+7].tolist()))
        if stop:
            break
    assert first is not None and not np.any(d.xfrc_applied)
    out=Path(os.environ['R04_OUTPUT'])/(tag+'-'+kind+'.json')
    data=gate.report
    out.write_text(json.dumps(dict(sequence=seq,review=data),allow_nan=False))
    final=seq[-1]
    return dict(perturb_N=push.tolist(),applied_ms=n,first_ms=first,stop=final['stop'],
                reason=data['failure'],after_first_ms=j-first,start_s=start,
                last_support_N=final['support_z_N'],contact_ms=data['contact_samples'],
                peak_force_N=data['peak_force_N'],peak_energy_J=data['peak_energy_J'],
                peak_corner_mm=data['peak_max_shift_m']*1000)


if __name__=='__main__':
    assert __debug__
    print(json.dumps({t:{k:probe(t,k) for k in ('rest','lift','in','out','light')}
                      for t in ('098','145','218')},indent=1,allow_nan=False))
