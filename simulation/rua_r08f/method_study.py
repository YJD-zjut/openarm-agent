"""Preflight recorded inputs at Basalt. No inference, no generated actions."""
from hashlib import sha256
from pathlib import Path
import json,os
from .arm_cell import notebook_context
from .area_probe import fact
from .desktop import adapt,hashes
from .gap_audit import records
from .method_reference import reference


def study(tag):
    h,d,get=records(tag)
    prefix=[dict(role='system',content='')]
    intro=notebook_context(prefix,[])[0]['content']
    rows=[]
    for i in range(len(list(d.glob('*.request.json')))):
        raw=fact(tag,str(i)+'.log')
        req=json.loads(get(str(i)+'.request.json'))
        msg=req['messages']
        name,sep,source=msg[0]['content'].partition(intro)
        assert sep and source and msg[0]['role']=='system'
        methods=[json.loads(r) for r in source.splitlines()]
        assert len(methods)==len({v['name'] for v in methods})
        first=dict(msg[0],content=name)
        rebuilt=notebook_context([first],[dict(function=v) for v in methods])
        assert rebuilt==msg[:1]
        new=reference(methods)
        alt=[dict(first,content=name+new),*msg[1:]]
        assert hashes(alt)==hashes(msg)==raw['image_sha']
        wire,audit=adapt(dict(req,messages=alt))
        assert bool(wire)==(audit['expected']<32760)
        if raw['submitted']:
            old=fact(tag,str(i)+'.wire')
            assert old['messages'][1:]==wire['messages'][1:] and old['tools']==wire['tools']
            assert raw['expected']==raw['usage']['prompt_tokens']
        row=dict(turn=i,original=raw['expected'],submitted=raw['submitted'],
             cached=(raw.get('usage') or {}).get('prompt_tokens_details',{}).get('cached_tokens'),
             new=audit['expected'],room=32760-audit['expected'],images=len(hashes(alt)),count=len(methods),
             signature_sha256=sha256(new.encode()).hexdigest())
        rows.append(row)
    return dict(tag=tag,code=h['code'],rows=rows)


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    assert __debug__ and job.name=='R08OF354'
    cases=[]
    for tag in ('351','352','337','336','332','330'):
        r=study(tag)
        (job/(tag+'.json')).write_text(json.dumps(r,indent=1,allow_nan=False))
        cases.append(r)
    print(json.dumps(dict(job=job.name,code=(job/'code').read_text().strip(),cases=cases,model_calls=0,
         scope='Fixed identical non-contract messages and tools. Input tokens only. Cached lengths '
               'are measurements of the originals. No new KV timing or action result inferred.'),
        indent=1,allow_nan=False))
