"""Single-token local prefill probe. No actor, execution, retries or tool routing."""
from hashlib import sha256
from pathlib import Path
from time import monotonic_ns
import json,os
from harness01.context import compact
from r01_v2_count import usage
from r01_v2_agent import send_http
from .gap_audit import records
from .area_probe import fact
from .desktop import ready,enc
from .epoch_window import Epoch
from .vision_window import VisionWindow


def prepare(case,epoch):
    tag=case['tag']
    h,d,get=records(tag)
    assert h['run']==case['run']==d.name
    hist=json.loads(get('history.json'))
    cache=Epoch(VisionWindow().manager)
    for t,m in enumerate(case['rows']):
        assert t==m['turn'] and m['submitted']
        src=fact(tag,str(t)+'.request.json')
        meta=fact(tag,str(t)+'.log')
        assert sha256(enc(src)).hexdigest()==meta['input_sha'] and meta['expected']==m['original']
        q,count=src,m['original']
        if epoch:
            q,v=cache.project(hist[:len(src['messages'])],src,lambda _:m.get('measured'))
            assert sha256(enc(q)).hexdigest()==m['draft_sha'] and v['retained']==m['retained']
            count=m['revised']
        # All prompts before turn 6 are identical between arms. Use 5 as
        # the warmup so each measured continuation starts with its parent.
        if t<6:assert q==src
        if t<5:continue
        wire=compact({k:v for k,v in q.items() if k!='profile'})
        assert wire['model']=='qwen4' and wire['stream'] is True and 'max_tokens' not in wire
        yield t,enc(dict(wire,max_tokens=1,stream=False)),count


def run(job):
    deploy=ready()
    index=Path(__file__).parent/'F361'
    data=(index/'report.json').read_bytes()
    digest=sha256(data).hexdigest()
    assert digest+'  runs/r08-jobs/R08OF361/report.json' in (index/'originals.sha256').read_text().splitlines()
    cases={r['tag']:r for r in json.loads(data)['cases']}
    trials=[]
    seen=set()
    for tag,epoch in (('352',False),('352',True),('358',True),('358',False)):
        mode='epoch' if epoch else 'linked'
        path=job/(tag+'-'+mode)
        path.mkdir()
        history=[]
        for t,wire,n in prepare(cases[tag],epoch):
            prefix=path/str(t)
            with prefix.with_suffix('.wire').open('xb') as f:f.write(wire)
            start=monotonic_ns()
            with prefix.with_suffix('.submit').open('x') as f:f.write(str(start))
            status,b=send_http(wire,float('inf'),timeout=None)
            end=monotonic_ns()
            with prefix.with_suffix('.raw').open('xb') as f:f.write(b)
            assert status==200
            r=json.loads(b)
            assert r['model']=='qwen4' and r['id'] and r['id'] not in seen
            seen.add(r['id'])
            usage(n,r,output_limit=1)
            u=r['usage']
            hit=u['prompt_tokens_details']['cached_tokens']
            assert type(hit) is int and 0<=hit<=n
            row=dict(turn=t,warmup=t==5,input_sha=sha256(wire).hexdigest(),
                     reply_sha=sha256(b).hexdigest(),usage=u,uncached=n-hit,
                     timings=r.get('timings'),started=start,received=end,seconds=(end-start)*1e-9)
            with prefix.with_suffix('.json').open('x') as f:json.dump(row,f,allow_nan=False)
            history.append(row)
        trials.append(dict(tag=tag,mode=mode,rows=history))
    return dict(job=job.name,code=(job/'code').read_text().strip(),deploy=deploy,source=digest,
                requests=len(seen),executed=False,trials=trials,
                scope='Turn 5 warmup, score 6 onward. Local one-token non-streaming limit, '
                      'fixed sealed inputs. Not task outcomes or full decoding latencies.')


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    assert __debug__ and job.name=='R08OF362'
    print(json.dumps(run(job),indent=1,allow_nan=False))
