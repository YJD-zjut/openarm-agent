"""Build and check a minimal, non-executable cross-review archive. Never run a model."""
from pathlib import Path
import gzip
import hashlib
import io
import json
import os
import re
import sys
import tarfile


def sha(b):
    return hashlib.sha256(b).hexdigest()


def load(b):
    return json.loads(b)


def check(path):
    with tarfile.open(path, 'r:xz') as archive:
        m = {}
        for entry in archive:
            assert entry.isfile() and entry.name not in m
            assert not entry.name.startswith('/') and '..' not in Path(entry.name).parts
            m[entry.name] = archive.extractfile(entry).read()
    def fetch(k):
        return load(m[k])
    def lines(k):
        return list(map(load,m[k].splitlines()))
    index = {k: (digest,int(n)) for digest,n,k in
             (row.split('\t',2) for row in m['index.tsv'].decode().splitlines())}
    for name,b in m.items():
        if name.startswith('client/'):
            assert index[name[7:]] == (sha(b),len(b))
    requests=fetch('audit.json')['requests']
    ids=set()
    usage=[]
    for i,row in enumerate(requests):
        assert row['turn']==i
        rid=row['request_id']
        assert rid not in ids
        ids.add(rid)
        r=fetch(f'client/{i}.response.json')
        assert r['client_request_id']==rid and r['delivery']=='reply_received'
        assert fetch(f'service/{rid}.wire.json')==dict(fetch(f'client/{i}.request.json'),client_request_id=rid)
        assert fetch(f'service/{rid}.response.json')=={k:v for k,v in r.items() if k!='delivery'}
        client=lines(f'journal/{rid}.jsonl')
        assert client[0]['event']=='post_intent' and client[-1]['event']=='transport_response'
        assert all(v['request_id']==rid for v in client)
        events=lines(f'service/requests/{rid}/events.jsonl')
        assert all(v['identity']['request_id']==rid for v in events)
        assert events[-1]['phase']==row['phase']=='completed'
        tokens=[]
        for t in lines(f'service/requests/{rid}/tokens.jsonl'):
            assert t['partial'] and t['start']==len(tokens)
            tokens.extend(t['token_ids'])
        assert tokens==r['token_ids'] and len(tokens)==r['usage']['completion_tokens']
        assert r['usage']==row['usage']
        usage.append(r['usage'])
    assert {Path(k).name.split('.')[0] for k in m if k.endswith('.wire.json')}==ids
    assert {Path(k).stem for k in m if k.startswith('journal/')}==ids
    assert len([k for k in index if re.fullmatch(r'\d+\.request\.json',k)])==len(ids)
    # Task scores are not inferred by the transport checker.
    summary=dict(id=fetch('audit.json')['run'],requests=len(ids),
                 usages={k:sum(v[k] for v in usage) for k in ('prompt_tokens','completion_tokens','total_tokens')},
                 original_files=len(index),original_bytes=sum(n for _,n in index.values()),
                 client_files=sum(k.startswith('client/') for k in m),
                 terminal=fetch('client/events.json')['termination'],
                 selected_solve_rows=len(lines('selected-solve.jsonl')))
    assert summary['usages']['total_tokens']==fetch('audit.json')['known_tokens']
    return summary


def package(run, post, client, out):
    assert run.name==load((post/'audit.json').read_bytes())['run']
    path=out/'subset.tar.xz'
    def add(name,b):
        rec=tarfile.TarInfo(name)
        rec.size=len(b)
        if name.endswith(('.json','.jsonl')):
            assert not re.search(br'/(?:home|data)/|Bearer [A-Za-z0-9]|-----BEGIN .*PRIVATE KEY',b),name
        tar.addfile(rec,io.BytesIO(b))
    with tarfile.open(path,'x:xz',preset=3) as tar:
        for name in ['index.tsv','audit.json','semantic-audit.json','release-results.jsonl']:
            if (post/name).is_file():
                add(name,(post/name).read_bytes())
        for row in (post/'index.tsv').read_text().splitlines():
            digest,n,name=row.split('\t',2)
            b=(run/name).read_bytes()
            assert sha(b)==digest and len(b)==int(n)
            if Path(name).suffix in {'.png','.json','.npz'}:
                add('client/'+name,b)
        service=post/'vlm-server/service'
        for p in sorted(service.rglob('*')):
            if p.is_file() and p.name not in ('pid.json','ready.json'):
                add('service/'+p.relative_to(service).as_posix(),p.read_bytes())
        for p in sorted((client/'requests').glob('*.jsonl')):
            add('journal/'+p.name,p.read_bytes())
        # Keep exact contact rows at high resolution for each transition and
        # every 10 ms elsewhere, preserving both contacts and absence of contact.
        selected=[]
        prev={}
        previous={}
        count=0
        with gzip.open(run/'solve.jsonl.gz') as f:
            for raw in f:
                x=load(raw)
                assert x['run']==run.name
                count+=1
                sig=(x['stage'],sorted(set((v['role'],tuple(v['body'])) for v in x['contacts'])))
                tick=round(x['solve_s']*1000)
                k=x['target']
                if sig!=prev.get(k):
                    prev[k]=sig
                    previous[k]=tick
                if tick%10==0 or tick-previous[k]<64 or (sig[0]=='lower' and any(v[0]=='hand' for v in sig[1])):
                    selected.append(raw)
        add('selected-solve.jsonl',b''.join(selected))
        add('scope.json',json.dumps(dict(raw_rows=count,selected=len(selected),
            selection='union per body: every 10ms, first 64ms from stage or role/body transition, lower with hand contact. Whole-run 1ms flows stay on both execution hosts.')).encode())
    result=check(path)
    (out/'checked.json').write_text(json.dumps(result,indent=2))
    print(result)


if __name__=='__main__':
    if len(sys.argv)==2:
        print(check(Path(sys.argv[1])))
    else:
        package(*map(Path,sys.argv[1:]),Path(os.environ['R04_OUTPUT']))
