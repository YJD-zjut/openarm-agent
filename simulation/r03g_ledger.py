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
    counts={'wires':'.wire','requests':'.response'}
    for key,suffix in counts.items():
        assert sum(k.endswith(suffix) for k in manifest)==a[key]
    assert a['steps']==len((p/'evaluation/trace.jsonl').read_bytes().splitlines())
    assert sum(json.loads(f.read_bytes())['usage']['total_tokens'] for f in p.glob('*.response'))==a['tokens']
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
                files=len(manifest),raw_bytes=size if local else None,**{k:a[k] for k in metrics})

metrics=['steps','wires','requests','tokens','infer_ms','file_span_s']
if __name__=='__main__':
    if not __debug__: raise RuntimeError('assertions required')
    rows=[audit(f'GS{i:02d}','--local' in sys.argv) for i in range(1,24)]
    sums={k:sum(r[k] for r in rows) for k in metrics+['files','raw_bytes'] if rows[0][k] is not None}
    print(json.dumps(dict(totals=sums,records=rows),indent=2))
