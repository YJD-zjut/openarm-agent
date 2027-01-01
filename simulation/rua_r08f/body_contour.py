"""F185 developer-only body rollouts. Reuses sealed joint records with no objects in scratch."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import time

import numpy as np
from plan import PADS, fk, mj
from rua_r08m.free_sweep import default_body
from .axis_timing import profile,references
from .episode_check import check
from .gap_audit import records


def inputs():
    # Duplicate trials remain identifiable, without counting identical
    # mechanical inputs as distinct evidence. Only reuse arm channels.
    seen={}
    matches=[]
    for p in sorted(Path('rua_r08f').glob('OF*/report.json')):
        if not (p.parent/'originals.sha256').is_file():
            continue
        tag=p.parent.name[2:]
        _,_,get=records(tag)
        stages=json.loads(get('stages.json'))
        for i,v in enumerate(stages):
            if v['label']!='withdraw_vertical':
                continue
            prev=stages[i-1]
            check(prev['label']=='release' and prev['finished_time']==v['initial_time'] and
                  prev['slide_goal']==v['slide_goal'] and 'retiming' not in v,'source')
            with np.load(BytesIO(get('physics.npz'))) as trace:
                times=trace['time']
                j=int((times<=v['initial_time']+1e-9).sum())-1
                delta=(v['initial_time']-times[j])*1000
                advance=round(delta)
                check(j>=0 and 0<=advance<10 and abs(advance-delta)<1e-6,'time')
                refs=trace['ctrl'][j,:16]
                check(refs[-1]==v['slide_goal'] and
                      np.array_equal(refs,trace['ctrl'][j-1,:16]),'settled reference')
                source=dict(qpos=trace['qpos'][j,:18],qvel=trace['qvel'][j,:18],ctrl=refs,
                    advance=advance,n=v['duration_ms'],goal=np.array(v['q_goal']))
                block=b''.join(np.asarray(a,dtype='<f8').tobytes() for a in source.values())
                key=sha256(block).hexdigest()
                samples=np.rint(1000*(times-v['initial_time'])).astype(int)
                sel=(samples>=0)&(samples<=v['duration_ms']+450)
                matches.append((key,tag,i,samples[sel],trace['qpos'][sel,9:16]))
                seen.setdefault(key,source)
    return seen,matches


def metrics(m,data,commands):
    # Mesh centres of both fingers, irrespective of which side is nearer any prop.
    pads=[m.geom(g).id for g in sorted(PADS)]
    calc=mj.MjData(m)
    ref=calc.qpos
    def measure(d):
        mj.mj_fwdPosition(m,d)
        return np.vstack((d.geom_xpos[pads],fk(d)[:3,3]))
    at0=measure(data)
    axis=at0[1]-at0[0]
    axis/=np.linalg.norm(axis)
    def peaks(rows):
        mm=(np.array(rows)-at0)*1000
        cross=mm[:,:2]@axis
        tcp=np.linalg.norm(mm[:,2,:2],axis=1)
        return dict(max_jaw_axis_mm=float(abs(cross).max()),
                    max_tcp_xy_mm=float(tcp.max()),
                    terminal_tcp_z_mm=float(mm[-1,2,2]))
    actual=[at0]
    predicted=[]
    tracked=[data.qpos[9:16].copy()]
    ref[:]=data.qpos
    for j in range(len(commands)+450):
        if j<len(commands):
            q=commands[j]
            ref[9:16]=q
            predicted.append(measure(calc))
            data.ctrl[8:15]=q
        mj.mj_step(m,data)
        actual.append(measure(data))
        tracked.append(data.qpos[9:16].copy())
    return dict(control_geometry=peaks(predicted),body=peaks(actual)),np.array(tracked)


def study():
    t0=time.monotonic()
    m=default_body()
    cohort,matches=inputs()
    rows=[]
    count=0
    profiles={}
    for key,source in cohort.items():
        n=source['n']
        base=mj.MjData(m)
        for name in ('qpos','qvel','ctrl'):
            getattr(base,name)[:]=source[name]
        for _ in range(source['advance']):
            mj.mj_step(m,base)
            count+=1
        subset=[w for w in matches if w[0]==key]
        record=dict(body_input_sha256=key,origin=[dict(tag=w[1],stage=w[2]) for w in subset],
                    advance_ms=source['advance'],base_ms=n)
        for mode in ('original','uniform','matched'):
            d=mj.MjData(m)
            d.qpos[:]=base.qpos
            d.qvel[:]=base.qvel
            d.ctrl[:]=base.ctrl
            c,details=profile(m,n,mode)
            profiles.setdefault(str(n),{})[mode]=details
            cmds=references(d.ctrl[8:15],source['goal'],c)
            result,arm=metrics(m,d,cmds)
            count+=len(arm)-1
            if mode=='original':
                for entry,(_,_,_,ix,actual) in zip(record['origin'],subset,strict=True):
                    entry['measured_rows']=len(ix)
                    entry['peak_arm_error_rad']=float(np.abs(arm[ix]-actual).max())
            record[mode]=result
        rows.append(record)
    return dict(elapsed_s=time.monotonic()-t0,distinct_inputs=len(rows),source_segments=len(matches),
             scratch_steps=count,model_calls=0,profiles=profiles,rows=rows)


if __name__=='__main__':
    print(json.dumps(study(),allow_nan=False,indent=1))
