"""Sealed lower studies. No agent, no real robot, no feedback from the observer."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import gzip,json,os
import numpy as np
from model import axes
from plan import fk,mj
from scipy.spatial.transform import Rotation
from .lower_timing import LowerTiming
from .near_lower import Descent,read
from .lower_study import inputs,load,table,SPEC,LowerRamp,STROKE
from .lower_checkpoint import predicates
from .release_study import ExitProbe


def sealed(number):
    root=Path(__file__).parent/f'F{number}'
    manifest={v:k for k,v in (l.split('  ',1)for l in (root/'originals.sha256').read_text().splitlines())}
    def raw(name):
        p=Path('runs/r08-jobs')/f'R08OF{number}'/name
        b=p.read_bytes()
        assert sha256(b).hexdigest()==manifest[str(p)]
        return b
    b=raw('report.json')
    assert b==(root/'report.json').read_bytes()
    return json.loads(b),raw


def origins():
    base=inputs()
    for n in (4,6):
        yield '385',n,base,base[4][n,'lower'],base[4][n,'carry'][0]['goal']
    base,_,_=read('391')
    report,raw=sealed(392)
    assert report['source']==base[0]['run']
    for row in report['controls']:
        assert row['paired_basis'] and not row['locked'] and row['error'] is None
        n=row['operation']
        b=raw(f'observed{n}/entry.npy')
        assert sha256(b).hexdigest()==row['entry_sha']
        yield '391',n,base,(row['meta'],np.load(BytesIO(b),allow_pickle=False)),row['carry']


def drag(m,tape,obs):
    n=next((j for j,v in enumerate(obs) if table(v)),None)
    if n is None:return None
    d=mj.MjData(m)
    def sample(x):
        mj.mj_setState(m,d,x,SPEC)
        mj.mj_kinematics(m,d)
        return fk(d)
    poses=np.array([sample(x) for x in tape[n:]])
    relative=(poses[:,:3,3]-poses[0,:3,3])@axes
    angle=Rotation.from_matrix(poses[:,:3,:3]@poses[0,:3,:3].T).magnitude()
    displacement=(np.array([v['xyz_m'] for v in obs[n:]])-obs[n]['xyz_m'])@axes
    shear=[]
    for r in obs[n:]:
        vec=sum((np.array(c['force_N']) for c in table(r) if c['force_N']),np.zeros(3))
        shear.append(np.linalg.norm((vec@axes)[:2]))
    return dict(first_to_nominal_end_ms=len(tape)-450-n,
            tip_plane_mm=float(np.max(np.linalg.norm(relative[:,:2],axis=1))*1000),
            tip_angle_deg=float(np.rad2deg(np.max(angle))),
            object_plane_mm=float(np.max(np.linalg.norm(displacement[:,:2],axis=1))*1000),
            all_peak_mm=-1000*min(c['gap_m']for v in obs[n:]for c in table(v)),
            mean_table_tangent_N=float(np.mean(shear[-450:])))


def baseline(tag,n,base):
    report,raw=sealed(389 if tag=='385' else 392)
    if tag=='385':
        record,=[v for v in report['cases'] if v['op']==n and v['mode']=='stroke']
        name='stroke'+str(n)
        measurement=record['observation']
    else:
        record,=[v for v in report['controls'] if v['operation']==n]
        name='observed'+str(n)
        measurement=record['observed']
    with np.load(BytesIO(raw(name+'/native.npz')),allow_pickle=False)as data:
        assert int(data['spec'])==int(SPEC)
        tape=data['tape']
    obs=[json.loads(v)for v in gzip.decompress(raw(name+'/solver.jsonl.gz')).splitlines()]
    assert len(obs)==len(tape)==measurement['ticks']
    return dict(tag=tag,op=n,mode='origin',observation=measurement,conditions=record['conditions'],
                drag=drag(base[2],tape,obs),error=None,locked=False,archived=True)


class Timed(LowerTiming,Descent):
    pass


def candidate(job,tag,n,base,entry,mode):
    probe=ExitProbe if mode in ('narrow','fixed') else Timed
    s=probe(base,entry,job/f'{tag}-{n}-{mode}')
    if mode=='narrow':
        s.ramp=LowerRamp(s.d.qpos[9:17],s.d.ctrl[15],.1*STROKE,s.m.opt.timestep)
    elif mode!='fixed':s.lower_timing=mode
    meta=entry[0]
    error=None
    try:s.move(np.array(meta['goal']),meta['slider'],'lower')
    except ValueError as exc:error=str(exc)
    finally:s.save()
    return dict(tag=tag,op=n,mode=mode,error=error,locked=s.locked,
                observation=s.summary(),conditions=predicates(s),
                drag=drag(s.m,s.tape,s.observations),steps=len(s.tape))


def run(job):
    load()
    out=[]
    for tag,n,base,entry,high in origins():
        out.append(baseline(tag,n,base))
        modes=['wait','half','full']
        if tag=='391':modes.extend(['fixed','narrow'])
        for mode in modes:out.append(candidate(job,tag,n,base,entry,mode))
    return dict(job=job.name,code=(job/'code').read_text().strip(),cases=out,
                scope='Fresh equal time shifted Ruckig vs retained controls, no release.')


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    assert __debug__ and job.name=='R08OF393'
    print(json.dumps(run(job),allow_nan=False,indent=1))
