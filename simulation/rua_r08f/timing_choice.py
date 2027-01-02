"""F398. Review blocked candidate sweeps. Never repeat a dispatched lower."""
from pathlib import Path
from io import BytesIO
import os,json
import numpy as np
from .timing_regression import finish,from_terminal
from .timing_study import sealed,origins,Timed,load,drag,predicates
from .lower_timing import validate
from .lower_checkpoint import state
from .near_lower import read


def scene_rows():
    r,raw=sealed(395)
    prev,old=sealed(393)
    for tag,n,base,start,high in origins():
        v,=[x for x in r['cases'] if x['tag']==tag and x['op']==n]
        assert v['source']==prev['job'][4:] and v['current']['mode']=='full'
        yield v,base,start,high,old,f'{tag}-{n}-full'
    for v in r['cases']:
        if v['source']=='F393':continue
        assert v['paired']
        tag,n=v['tag'],v['op']
        base,_,_=read(tag)
        assert base[0]['run']==v['source']
        folder=f'{tag}-{n}'
        x=np.load(BytesIO(raw(folder+'/entry.npy')),allow_pickle=False)
        yield v,base,(v['entry'],x),v['high'],raw,folder+'/candidate'


def check(job,record,base,start,high,raw,source):
    tag,n=record['tag'],record['op']
    result=dict(tag=tag,op=n)
    path=job/f'{tag}-{n}'
    s=Timed(base,start,path)
    s.lower_timing='checked'
    checks=[]
    original=s.planner.check
    def observe(d,p):
        bad=original(d,p)
        checks.append(dict(nodes=len(p),bad=bad))
        return bad
    s.planner.check=observe
    meta,x=start
    q=np.array(meta['goal'])
    first=record['current']
    if first['error'] is None:
        assert record['release']['end']=='complete'
        prior,=json.loads(raw(source+'/stages.json'))
        a=s.d.ctrl[8:].copy()
        b=np.r_[q,meta['slider']]
        ms=int(max(.65,1.9*np.max(abs(a[:7]-b[:7])))*1000)
        assert not original(s.d,[s.d.qpos[9:16],q])
        u,data=validate(s,ms,a,b,*s.segment_progress('lower',ms))
        assert data==prior['retiming'] and data['descent']=='full'
        assert len(checks)==1 and not checks[0]['bad']
        assert not s.tape and np.array_equal(state(s.m,s.d),x)
        return dict(result,preserved=True,steps=0,checks=checks,retiming=data)
    assert (first['error']=='lower_command_collision' and first['steps']==0 and
            not first['locked'] and 'release' not in record)
    error=None
    try:s.move(q,meta['slider'],'lower')
    except ValueError as exc:error=str(exc)
    finally:s.save()
    assert len(checks)>=3 and not checks[0]['bad'] and checks[1]['bad']
    result.update(preserved=False,checks=checks,error=error,steps=len(s.tape),locked=s.locked,
                  observed=s.summary(),conditions=predicates(s),drag=drag(s.m,s.tape,s.observations))
    if s.stages:result['retiming']=s.stages[-1]['retiming']
    if not error and not s.locked:
        terminal=from_terminal(meta,state(s.m,s.d),result['conditions'])
        result['release']=finish(path/'exit',base,terminal,s.stages,result['conditions'],high)
    return result


def run(job):
    load()
    root=Path(__file__).parent/'F397'
    old=(root/'completed.jsonl').read_bytes()
    manifest={k:v for v,k in (l.split('  ',1) for l in (root/'originals.sha256').read_text().splitlines())}
    from hashlib import sha256
    assert sha256(old).hexdigest()==manifest['runs/r08-jobs/R08OF397/completed.jsonl']
    out=list(map(json.loads,old.splitlines()))
    assert len(out)==9 and all(r['preserved'] and not r['steps'] for r in out)
    for idx,args in enumerate(scene_rows()):
        if idx<9:
            assert all(args[0][k]==out[idx][k] for k in ('op','tag'))
            continue
        item=check(job,*args)
        with (job/'completed.jsonl').open('a') as f:
            print(json.dumps(item,allow_nan=False),file=f)
        out.append(item)
    assert len(out)==20
    return dict(job=job.name,code=(job/'code').read_text().strip(),cases=out,
                scope='First nine checks retained from F397. Independent equal-duration candidates from F395. No attempt is resumed.')


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    assert __debug__ and job.name=='R08OF398'
    print(json.dumps(run(job),allow_nan=False,indent=1))
