"""Audit isolated S023 requests and D014 projected copies. No tool dispatch."""
from .contrast14 import SRC,OUT,load
from hashlib import sha256
import tarfile,json

src=load('R06S023')
d=SRC/'R06D014'
manifest={name:h for h,name in (line.split(None,1) for line in (d/'originals.sha256').read_text().splitlines())}
assert len(manifest)==6
archive=d/'subset.tar.xz'
assert sha256(archive.read_bytes()).hexdigest()==(d/'subset.sha256').read_text().split()[0]
data={}
with tarfile.open(archive) as t:
    for p in t:
        assert p.isfile() and p.name not in data
        raw=t.extractfile(p).read()
        assert sha256(raw).hexdigest()==manifest[p.name]
        data[p.name]=json.loads(raw)
assert data.keys()==manifest.keys()
def old(file):return json.loads(src['content'][src['run']+'/'+file])
iso,=[e['receipt'] for e in src['log'] if e['kind']=='isolated']
rows=[]
for n in (51,55,65):
    file=f'{n}.wire'
    w,v=old(file),data[file]
    assert w['messages'][1:]==v['messages'][1:] and w['messages'][0]['role']=='system'
    assert dict(w,messages=v['messages'],max_tokens=v['max_tokens'])==v
    assert dict(v['messages'][0],content=w['messages'][0]['content'])==w['messages'][0]
    head=w['messages'][0]['content']
    assert v['messages'][0]['content'].startswith(head)
    extra=v['messages'][0]['content'][len(head):]
    body=extra[extra.index('{'):]
    note,end=json.JSONDecoder().raw_decode(body)
    assert note==dict(execution=iso['execution'],status='unknown',execution_permission=False,
        unverified_first_report=iso['unverified_backend_report']['evidence']['reported_first'],
        dispatch_start_step=iso['physical_feedback']['start_step'])
    def summary(req,obj):
        ans,=obj['choices']
        msg=ans['message']
        u=obj['usage']
        assert u['total_tokens']==u['prompt_tokens']+u['completion_tokens']
        return dict(tools=[c['function']['name'] for c in msg.get('tool_calls') or []],
                    usage=u,max_tokens=req['max_tokens'],finish=ans['finish_reason'])
    a=summary(w,old(f'{n}.response'))
    b=summary(v,data[f'{n}.response'])
    row=dict(turn=n,original=a,probe=b,extra=extra,tail=body[end:])
    print(n,a,b,flush=True)
    rows.append(row)
total=sum(r['probe']['usage']['total_tokens'] for r in rows)
base=sum(old(f'{n}.response')['usage']['total_tokens'] for n in range(51,67))
print('original turns 51-66',base,'independent probes',total)
(OUT/'result.json').write_text(json.dumps(dict(sha=manifest,cases=rows,original_51_to_66=base,total=total),indent=2))
