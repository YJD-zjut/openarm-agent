"""Audit GS archive (optionally include local full-run files); no execution."""
from pathlib import Path
from hashlib import sha256
import json,sys
from r02e_audit import verify

def audit(tag,local):
    p=Path('r03c_data')/tag
    verify(p)
    a=json.loads(p.with_suffix('.json').read_bytes())
    digest=(p/'files.json').read_bytes()
    manifest=json.loads(digest)
    raw=Path('runs')/a['id']
    assert sum(k.endswith('.wire') for k in manifest)==a['wires']
    replies={k:json.loads((p/k).read_bytes()) for k in manifest if k.endswith('.response')}
    failures=[dict(turn=Path(k).stem,error=r['error'],usage=r.get('usage'))
              for k,r in replies.items() if r.get('error')]
    assert sorted(failures,key=lambda e:int(e['turn']))==a.get('errors',[])
    assert len(replies)==a['requests']+len(failures)
    assert all(Path(k).stem+'.wire' in manifest for k in replies)
    assert sum(r['usage']['total_tokens'] for r in replies.values() if not r.get('error'))==a['tokens']
    extra={}
    if failures:
        extra=dict(responses=len(replies),failed_responses=failures,
                   missing_usage=sum(r['usage'] is None for r in failures),
                   failed_reported_tokens=sum(r['usage']['total_tokens'] for r in failures if r['usage'] is not None))
    assert a['steps']==len((p/'evaluation/trace.jsonl').read_bytes().splitlines())
    assert {f.name for f in p.glob('*.response')}==set(replies)
    size=0
    for k,h in manifest.items():
        if local:
            b=(raw/k).read_bytes()
            assert sha256(b).hexdigest()==h,(tag,k)
            size+=len(b)
        asset=p/(k+".gz")
        if k.endswith((".npz",".xml")) and asset.exists():
            import gzip
            assert sha256(gzip.decompress(asset.read_bytes())).hexdigest()==h
        if k.endswith('.gz'):
            assert sha256((p/k).read_bytes()).hexdigest()==h
    return dict(tag=tag,run=str(raw),sha256_manifest=sha256(digest).hexdigest(),
                files=len(manifest),raw_bytes=size if local else None,**extra,**{k:a[k] for k in metrics})

metrics=['steps','wires','requests','tokens','infer_ms','file_span_s']
if __name__=='__main__':
    if not __debug__: raise RuntimeError('assertions required')
    rows=[audit(f'GS{i:02d}','--local' in sys.argv) for i in range(1,24)]
    sums={k:sum(r[k] for r in rows) for k in metrics+['files','raw_bytes'] if rows[0][k] is not None}
    print(json.dumps(dict(totals=sums,records=rows),indent=2))
