"""F360. Fixed in-order prompts and local tokenizer. No generation."""
from hashlib import sha256
from harness01.context import compact
from pathlib import Path
import os,json
from .gap_audit import records
from .area_probe import fact
from .vision_window import VisionWindow
from .epoch_window import Epoch,header
from .desktop import adapt,hashes,enc


def extends(a,b):
    if not a or header(a)!=header(b):return False
    n=len(a['messages'])
    return n<len(b['messages']) and enc(a['messages'])==enc(b['messages'][:n])


def study(tag):
    h,d,get=records(tag)
    win=VisionWindow()
    epoch=Epoch(win.manager)
    hist=json.loads(get('history.json'))
    prior=previous=None
    rows=[]
    for t in range(len(list(d.glob('*.request.json')))):
        q=fact(tag,f'{t}.request.json')
        log=fact(tag,f'{t}.log')
        assert sha256(enc(q)).hexdigest()==log['input_sha']
        a=q['messages']
        src=hist[:len(a)]
        def measure(candidate):
            return adapt(candidate)[1]['expected']
        alt,meta=epoch.project(src,q,measure)
        b=alt['messages']
        assert len(a)==len(b)==len(src)
        assert hashes(a)==hashes(b)==log['image_sha']
        kept=meta['retained']
        for i,(u,v) in enumerate(zip(a,b,strict=True)):
            if i in kept:
                assert i<len(previous['messages']) and enc(previous['messages'][i])==enc(v)
                assert v['role']==u['role']=='tool'
                assert v['tool_call_id']==u['tool_call_id']==src[i]['tool_call_id']
            else:assert enc(u)==enc(v)
        if kept:
            assert extends(previous,alt)
            assert a[len(previous['messages']):]==b[len(previous['messages']):]
        original=log['expected']
        count=meta['measured'] if kept else original
        assert not kept or count<=win.manager.max_prompt_tokens
        if log['submitted']:
            wire=fact(tag,f'{t}.wire')
            assert wire==dict(compact({k:v for k,v in q.items() if k!='profile'}),max_tokens=32760-original)
            assert log['usage']['prompt_tokens']==original
        assert sha256(enc(q)).hexdigest()==log['input_sha']
        rows.append(dict(turn=t,**meta,original=original,submitted=log['submitted'],
           cached=(log.get('usage') or {}).get('prompt_tokens_details',{}).get('cached_tokens'),
           revised=count,original_append=extends(prior,q),append=extends(previous,alt),
           images=len(log['image_sha']),draft_sha=sha256(enc(alt)).hexdigest()))
        prior,previous=q,alt
    return dict(tag=tag,run=d.name,source=h['code'],rows=rows)


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    assert __debug__ and job.name=='R08OF361'
    cases=[]
    for tag in ('351','352','357','358','337','330'):
        trial=study(tag)
        (job/(tag+'.json')).write_text(json.dumps(trial,indent=1,allow_nan=False))
        cases.append(trial)
    print(json.dumps(dict(code=(job/'code').read_text().strip(),job=job.name,cases=cases,
                     model_calls=0,scope='Fixed histories and image hashes. Exact serialized prefix '
                     'eligibility is not a measured KV hit or latency.'),indent=1,allow_nan=False))
