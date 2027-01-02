"""F386. Post-hoc only. At the last lower solve and release decision, not a policy state."""
import gzip,json,os
from io import BytesIO
from itertools import groupby
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from model import axes,make
from plan import mj,PADS,fk
from rua_r08m.foundation.plane import offset
from rua_f.loads import channels
from .support_map import ORIGIN
from .gap_audit import records


def pad(row,pads):
    return pads=={k for c in row['contacts'] if c['role']=='hand'for k in c['geom'] if k in pads}


def table(r):
    return [c for c in r['contacts'] if c['role']=='table']


def millimeters(q,plane):
    return 1000*float((np.asarray(q)-ORIGIN)@plane)


def geometry(m,states,layout,target,bounds):
    """Real poses in the independent trace only. No interpolation to a release instant."""
    j=layout[target]
    h=m.geom(target).size
    d=mj.MjData(m)
    rows=[]
    t=states['time']
    for at in bounds:
        k=int(np.argmin(abs(t-at)))
        d.qpos[:]=states['qpos'][k]
        mj.mj_kinematics(m,d)
        T=fk(d)
        a=d.qpos[j:j+7]
        R=Rotation.from_quat(np.roll(a[3:],-1)).as_matrix()
        # Orientations sampled in the support frame, including tilt and yaw.
        rows.append(dict(request_s=at,sample_s=float(t[k]),xyz=a[:3].tolist(),
                    tilt_deg=float(np.rad2deg(np.arccos(np.clip(axes[:,2]@R[:,2],-1,1)))),
                    floor_mm=millimeters(a[:3],axes[:,2])-1000*float(abs(axes[:,2]@R)@h),
                    in_tcp_mm=(1000*T[:3,:3].T@(a[:3]-T[:3,3])).tolist(),
                    tcp_z_mm=1000*offset(T),slide_mm=1000*float(d.qpos[16])))
    return rows


def observe(tag):
    h,p,get=records(tag)
    ops=json.loads(get('operations.json'))
    stages=json.loads(get('stages.json'))
    m=make(json.loads(get('config.json')))
    pads={m.geom(k).id for k in PADS}
    layout=json.loads(get('layout.json'))
    descents=[(i,w) for i,w in enumerate(stages) if w['label']=='lower' and 'finished_time' in w]
    if not descents:return []
    bounds=set()
    for i,w in descents:
        a,b=(round(w[k]*1000) for k in ('initial_time','finished_time'))
        bounds.update(range(a,b+12))
        bounds.add(round(next(x for x in reversed(stages[:i]) if x['label']=='close')['finished_time']*1000))
    traces={k:{} for k in layout}
    with gzip.GzipFile(fileobj=BytesIO(get('solve.jsonl.gz'))) as f:
        for line in f:
            t=round(float(line.split(b'"solve_s":',1)[1].split(b',',1)[0])*1000)
            if t not in bounds:continue
            row=json.loads(line)
            assert row['run']==p.name and row['frame']=='world'
            assert t not in traces[row['target']]
            traces[row['target']][t]=row
    with np.load(BytesIO(get('physics.npz')),allow_pickle=False) as data:
        states={k:data[k] for k in ('time','qpos')}
    out=[]
    for i,w in descents:
        a,b=(round(w[k]*1000) for k in ('initial_time','finished_time'))
        n,=[o for o in ops if (o['actual_before']['sim_time']<=w['initial_time']
                               and o['actual_after']['sim_time']>=w['finished_time'])]
        start=next(s for s in reversed(stages[:i]) if s['label']=='close')
        ct=round(1000*start['finished_time'])
        choices=[k for k,r in traces.items() if pad(r.get(a,dict(contacts=[])),pads)]
        if len(choices)!=1:
            out.append(dict(tag=tag,operation=n['operation_number'],missing='no_unique_start_pair'))
            continue
        name,=choices
        track=traces[name]
        interval=[track[j] for j in range(a,b)]
        assert all(v['stage']=='lower' for v in interval)
        assert interval[-1]['post_s']==w['finished_time'] and interval[0]['solve_s']==w['initial_time']
        assert len(interval)==w['duration_ms']+450
        close=track[ct]
        A=np.asarray(start['actual_tcp'])
        B=np.asarray(w['actual_tcp'])
        assert close['solve_s']==start['finished_time'] and pad(close,pads)
        ref=A[:3,:3].T@(np.array(close['xyz_m'])-A[:3,3])
        def summary(v):
            g=table(v)
            return dict(t=v['solve_s'],label=v['stage'],pads=pad(v,pads),desk=len(g),
                        gap_mm=min((c['gap_m']*1000 for c in g),default=None),
                        hand_up_N=float(channels(v,[0,0,1])[0]),
                        table_up_N=float(channels(v,[0,0,1])[1]),z_speed_mm_s=1000*v['z_pre_m_s'])
        # The sample at time b was integrated only by the next stage, if any.
        # At release the controller uses mj_forward at this pre-step pose.
        entry=track.get(b)
        dwell=interval[-450:]
        group=[dict(touch=k,ms=len(list(g))) for k,g in groupby(dwell,key=lambda v:bool(table(v)))]
        support=[channels(x,[0,0,1])[1] for x in dwell]
        load=-dwell[0]['mass_kg']*m.opt.gravity[2]
        poses=geometry(m,states,layout,name,[start['finished_time'],w['initial_time'],w['finished_time']])
        row=dict(tag=tag,run=p.name,operation=n['operation_number'],target=name,reason=n.get('reason'),
            status=n['status'],released='release' in n['stages'],t0_ms=a,t1_ms=b,
            all_paired=all(pad(x,pads) for x in interval),other=any(
            c['role']=='other' for x in interval for c in x['contacts']),
            estimated_tcp_at_close_mm=offset(A)*1000,desk_normal_error_from_close_mm=
                float(1000*((B[:3,3]-A[:3,3])@axes[:,2])),
            target_normal_error_from_close_mm=float(1000*((np.array(w['nominal_tcp'])[:3,3]-A[:3,3])@axes[:,2])),
            slide_change_mm=1000*(w['slide_m']-start['slide_m']),poses=poses,
            dwell_touch_ms=sum(bool(table(x)) for x in dwell),transitions=len(group)-1,last=group[-1],
            weight_N=float(load),dwell_table_mean_N=float(np.mean(support)),
            max_depth_mm=-min([0.]+[c['gap_m']*1000 for x in interval for c in table(x)]),
            decision=summary(entry) if entry else None,dropout=[],
            tags='Independently solved. Contact is not proof of load transfer.')
        if entry:
            row['displacement_from_latch_mm']=(1000*(entry['xyz_m']-(B[:3,3]+B[:3,:3]@ref))).tolist()
        if n.get('reason')=='release_interlock':
            row['dropout']=[summary(track[j])for j in range(b-12,b+12)if j in track]
            row['end_contacts']=[dict(role=c['role'],gap_mm=1000*c['gap_m'])for c in track[max(track)]['contacts']]
            row['dwell_runs']=group
            row['end_s']=track[max(track)]['post_s']
            row['stop']=stages[-1].get('guard')
            row['after_release_interlock']=[x['label'] for x in stages[i+1:]]
        out.append(row)
    return out


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    assert __debug__ and job.name=='R08OF386'
    cases=[row for n in (351,352,357,358,370,371,376,380,381,385) for row in observe(str(n))]
    print(json.dumps(dict(job=job.name,code=(job/'code').read_text().strip(),cases=cases,
        scope='Post-run geometry and solved support. 100 Hz poses are neighbors only. '
              'No historical grade edit, control change or model.'),allow_nan=False,indent=1))
