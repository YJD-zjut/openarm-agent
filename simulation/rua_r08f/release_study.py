"""F390: start isolated release/withdraw comparisons from sealed terminal states.

Developer tool only. No live model, original controller, or implicit retry.
"""
import json,os
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from itertools import groupby
import numpy as np
from model import axes
from plan import mj,fk
from rua_f.loads import channels
from .lower_study import Probe,inputs,match,load
from .lower_history import table
from .lower_checkpoint import predicates,state,SPEC
from .retreat import HandExit


class ExitProbe(HandExit,Probe):
    """Same HandExit and ContactReview order as the online paired body."""


def bind(job,base,c):
    n=c['op']
    mode=c['mode']
    trial=c.get('from_job','R08OF389')
    assert trial in ('R08OF388','R08OF389') and not base[3].get('margin11')
    root=Path(__file__).parent/trial[4:]
    manifest={k:h for h,k in (r.split('  ',1)for r in (root/'originals.sha256').read_text().splitlines())}
    def get(name):
        p=Path('runs/r08-jobs')/trial/(mode+str(n))/name
        b=p.read_bytes()
        assert sha256(b).hexdigest()==manifest[str(p)]
        return b
    with np.load(BytesIO(get('native.npz')),allow_pickle=False) as a:
        assert int(a['spec'])==int(SPEC)
        last=a['last']
    stage,=json.loads(get('stages.json'))
    meta,_=base[4][n,'lower']
    end=c['conditions']
    assert (not c['locked'] and not c['reason'] and not end['lost'] and
            stage['finished_time']==end['t']==last[0] and stage['label']=='lower')
    entry=dict(meta,t=end['t'],support=end['support'],lost=end['lost']),last
    s=ExitProbe(base,entry,job/(mode+str(n)))
    s.stages.append(stage)
    assert predicates(s)==end and np.array_equal(state(s.m,s.d),last)
    assert np.array_equal(c['arm_final'],s.d.ctrl[8:15]) and c['jaw_command_mm']==1000*s.d.ctrl[15]
    return s


def effect(s,initial,tcp):
    rows=s.observations
    if not rows:return None
    far=[x for x in rows if x['stage']!='release']
    pos=np.array([x['xyz_m'] for x in rows])
    tcp_end=fk(s.d)[:3,3]
    touch=[bool(table(x)) for x in rows]
    gaps=[len(list(g)) for k,g in groupby(touch) if not k]
    hand=[any(c['role']=='hand' for c in x['contacts']) for x in rows]
    weight=-float(s.m.body(s.obj).mass[0]*s.m.opt.gravity[2])
    load=np.array([channels(x,[0,0,1])[1] for x in rows])/weight
    tail=min(1100,len(rows))
    return dict(total=len(rows),desk_ticks=sum(touch),gap_runs_ms=gaps,hand_ticks_during_exit=sum(
                  any(c['role']=='hand' for c in x['contacts']) for x in far),
                foreign_ticks=sum(any(c['role']=='other'for c in x['contacts']) for x in rows),
                last_hand_ms=1+max((j for j,b in enumerate(hand) if b),default=-1),
                peak_table_weights=float(load.max()),final_mean_weights=float(np.mean(load[-tail:])),
                final_window_ms=tail,final_table_ticks=sum(touch[-tail:]),
                final_span_mm=float(np.linalg.norm(np.ptp(pos[-tail:],axis=0))*1000),
                peak_com_motion_mm=float(np.linalg.norm(pos-initial,axis=1).max()*1000),
                min_delta_mm=float(np.min((pos-initial)@axes[:,2])*1000),
                peak_delta_mm=float(np.max((pos-initial)@axes[:,2])*1000),
                last_pos_m=pos[-1].tolist(),tip_rise_mm=float((tcp_end-tcp)@axes[:,2]*1000),
                opening_mm=(1000*s.d.qpos[16:18]).tolist())


def attempt(job,base,c):
    n=c['op']
    s=bind(job,base,c)
    ref=base[4][n,'carry'][0]
    start=s.d.xpos[s.obj].copy()
    wrist=fk(s.d)[:3,3].copy()
    stage='release'
    error=None
    try:
        # The original release interlock and all live motion checks are active.
        s.release()
        stage='withdraw'
        s.move(np.array(ref['goal']),.044,'withdraw')
        stage='rest'
        s.step(1100)
        stage='finished'
    except ValueError as exc:
        error=str(exc)
    finally:
        s.save()
    measure=effect(s,start,wrist)
    report=s._release_review.report if s._release_review is not None else None
    comparison=None
    if c['mode']=='legacy' and n==4:
        assert stage=='finished'
        comparison=match(s,base)
    return dict(op=n,mode=c['mode'],from_conditions=c['conditions'],attempt=s.ops[-1]['attempt_id'],
                start_m=start.tolist(),stage=stage,error=error,locked=s.locked,
                stops=report,comparison=comparison,effect=measure)


def run(job):
    base=inputs()
    load()
    old=json.loads((Path(__file__).parent/'F389'/'report.json').read_bytes())
    assert old['origin']==base[0]['run'] and len(old['cases'])==8
    assert old['cases'][0]['mode']=='legacy' and old['cases'][0]['op']==4
    out=[]
    for c in old['cases']:
        if c['op']==6 and c['mode']=='legacy':
            continue  # That veto has already been measured in F387.
        case=attempt(job,base,c)
        with (job/(c['mode']+str(c['op']))/'result.json').open('x') as f:
            json.dump(case,f,allow_nan=False)
        out.append(case)
    return dict(job=job.name,code=(job/'code').read_text().strip(),origin=old['job'],
                cases=out,scope='Closed developer comparisons, no model decision, no changed evaluation.')


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    assert __debug__ and job.name=='R08OF390'
    print(json.dumps(run(job),allow_nan=False,indent=1))
