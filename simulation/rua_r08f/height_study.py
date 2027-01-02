"""F382. Fixed explicitly requested snapshots, no action, no model call."""
from hashlib import sha256
from io import BytesIO
import gzip,json,os
from pathlib import Path
from time import perf_counter
import numpy as np
from PIL import Image
from scipy.spatial.transform import Rotation
from model import axes,K,make
from plan import PADS
from rua_r08m.foundation.controls import check_sensor
from rua_r08m.foundation.balance import one
from .gap_audit import records
from .carried_height import readback
from .landing_depth import prior,read_anchor
from .support_map import ORIGIN
from .cell_view import exact


def camera(get,run,r):
    sid=r['snapshot_id']
    assert len(sid)==32 and all(c in '0123456789abcdef' for c in sid)
    v=json.loads(get(sid+'.json'))
    b=v['frames']['d415']
    p=sid+'d415'
    assert v['run_id']==run and v['snapshot_id']==sid and v['operation_number']==r['operation_number']
    assert v['sim_time']==r['clock']['sample_s']==b['sim_time']
    assert exact(v['tcp_pose'],r['tcp_pose']) and r['slide_m']==v['slide_m']
    assert b['components']['aligned'] and exact(b['components']['intrinsics'],K['d415'])
    assert b['components']['image']==p+'.png' and b['components']['depth_m']==p+'.npy'
    return (np.asarray(Image.open(BytesIO(get(p+'.png')))),
            np.load(BytesIO(get(p+'.npy')),allow_pickle=False),np.array(b['T_base_optical']))


def freeze(trace,cid,at,reads):
    """Conservative actual wall time, not an estimate of how an object moved."""
    done=one([r for r in trace if r['event']=='runtime_call' and
              r['cid']==cid and r['stage']=='returned'])['host_ns']
    motions={r['cid']:r for r in trace if r['event']=='motion_interval' and r.get('first_ns')}
    starts={r['turn']:r['send_ns'] for r in trace if r['event']=='stream_send'}
    spans=[(starts[r['turn']],r['last_payload_ns']) for r in trace
           if r['event']=='stream_end' and r.get('last_payload_ns')]
    for event in trace:
        end=event['host_ns']
        if end<done:continue
        if event['event'] in ('idle_started','idle_interval','scheduler_closed'):break
        if event['event']!='program_component':continue
        key=event['cid']
        if key in motions:
            until=motions[key]['start_s']
        elif key in reads:
            until=reads[key]
        else:continue
        if until!=at:break
        overlap=sum(max(0,min(b,end)-max(a,done)) for a,b in spans)
        assert 0<=overlap<=end-done
        return dict(until=event['tool'],next_cid=key,next_turn=event['turn'],start_ns=done,
                    end_ns=end,ms=round((end-done)/1.e6,3),generation_ms=round(overlap/1.e6,3))


def optical(tag):
    h,d,get=records(tag)
    trace=list(map(json.loads,get('runtime.jsonl').splitlines()))
    ops=json.loads(get('operations.json'))
    stages=json.loads(get('stages.json'))
    events=json.loads(get('events.json'))
    all_images=[(c['i'],x['id'],x['result']) for c in events['calls']
                for x in c['result'].get('components',[])
                if x['tool']=='get_robot_snapshot' and x['result'].get('snapshot_id')]
    times={k:r['clock']['sample_s'] for _,k,r in all_images}
    rows=[]
    for turn,key,r in all_images:
        n=r['operation_number']
        at=times[key]
        current_op=ops[:n]
        if n:
            assert current_op[-1]['actual_after']['sim_time']<=at
        source=prior(current_op,stages,at)
        item=dict(turn=turn,cid=key,snapshot=r['snapshot_id'],at=at,operation=n)
        if source is not None:
            start=perf_counter()
            region=read_anchor(get,d.name,*source)
            f=camera(get,d.name,r)
            capture=perf_counter()
            row=readback(r,f,source,region)
            elapsed=perf_counter()-capture
            check_sensor(row)
            item.update(estimate=row,compare_ms=elapsed*1000,decode_ms=1000*(capture-start),
                        paused=freeze(trace,key,at,times))
        rows.append(item)
    return dict(tag=tag,run=d.name,rows=rows)


def match(case):
    h,d,get=records(case['tag'])
    rows=[x for x in case['rows'] if x.get('estimate')]
    if not rows:return
    m=make(json.loads(get('config.json')))
    pads={m.geom(k).id for k in PADS}
    layout=json.loads(get('layout.json'))
    states=np.load(BytesIO(get('physics.npz')),allow_pickle=False)
    clock=states['time']
    qpos=states['qpos']
    wanted={round(r['at']*1000) for r in rows}
    contacts={}
    with gzip.GzipFile(fileobj=BytesIO(get('solve.jsonl.gz'))) as f:
        for line in f:
            t=round(float(line.split(b'"solve_s":',1)[1].split(b',',1)[0])*1000)
            if t not in wanted:continue
            x=json.loads(line)
            assert x['run']==d.name and x['frame']=='world'
            touch=x['contacts']
            both={g for c in touch if c['role']=='hand' for g in c['geom'] if g in pads}==pads
            if not both:continue
            assert t not in contacts
            name=x['target']
            k=layout[name]
            size=m.geom(name).size
            xyz=np.array(x['xyz_m'])
            center=(xyz-ORIGIN)@axes[:,2]
            near=int(np.argmin(abs(clock-x['solve_s'])))
            v=qpos[near,k:k+7]
            R=Rotation.from_quat(np.roll(v[3:7],-1)).as_matrix()
            radius=abs(axes[:,2]@R)@size
            contacts[t]=dict(time=x['solve_s'],target=name,other=any(c['role']!='hand' for c in touch),
                exact_lower_bound_mm=1000*(center-np.linalg.norm(size)),
                neighbor_ms=1000*(clock[near]-x['solve_s']),
                neighbor_bottom_mm=1000*((v[:3]-ORIGIN)@axes[:,2]-radius))
    for r in rows:
        t=round(1000*r['at'])
        rec=contacts.get(t)
        if rec:
            assert rec['time']==r['at']
            rec=dict(rec,estimate_minus_neighbor_mm=r['estimate']['estimated_bottom_above_desk_mm'][0]-
                     rec['neighbor_bottom_mm'])
        r['independent_pair']=rec


def study(job):
    tags=[p.name[2:] for p in sorted(Path(__file__).parent.glob('OF[3][0-9][0-9]'))
          if 'OF309'<=p.name<='OF381']
    cases=[optical(t) for t in tags]
    raw=json.dumps(cases,allow_nan=False).encode()
    with (job/'optical.json').open('xb') as f:f.write(raw)
    for case in cases:match(case)
    return dict(job=job.name,code=(job/'code').read_text().strip(),optical=sha256(raw).hexdigest(),
                cases=cases,scope='Completed same-table closes with public snapshot reads. '
                'An unmatched grasp or evidence gap does not imply empty. No actuation. '
                'Paused window ends at a new snapshot or a moving RPC, before processing; '
                'only if the simulation time was unchanged. Stream overlap through last payload.')


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    assert __debug__ and job.name=='R08OF382'
    print(json.dumps(study(job),indent=1,allow_nan=False))
