"""Bind received measurements to source snapshots, including zero readings."""
import json,sys
from pathlib import Path
from r02_pack import restore

def audit(tag):
    src=Path('r03c_data')/tag
    restore(src,None)
    events=list(map(json.loads,next(src.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
    samples={e['snapshot_id']:e['state']['id'] for e in events if e['kind']=='sample'}
    gaps={e['snapshot_id']:e for e in events if e['kind']=='depth_gap'}
    receipts={e['call_id']:e['result'] for e in events if e['kind']=='receipt'}
    result=[]
    for f in sorted(src.glob('*.response'),key=lambda x:int(x.stem)):
        w=json.loads((src/(f.stem+'.wire.refs')).read_bytes())
        calls=json.loads(f.read_bytes())['choices'][0]['message'].get('tool_calls') or []
        attached=[]
        paths=[]
        for m in w['messages']:
            if m['role']=='tool':
                r=json.loads(m['content'])
                if 'gap_path' in (r.get('prediction') or {}):
                    assert r==receipts[m['tool_call_id']]
                    paths.append(r['ref'])
            if not isinstance(m['content'],list):continue
            text=m['content'][0].get('text','')
            if 'measured_aperture' not in text:continue
            meta=json.loads(text)
            ref=meta['snapshot']['snapshot_id']
            counts=meta['measured_aperture']['depth_samples_between_current_fingertips']
            assert samples[ref]==meta['snapshot']['state_id']
            assert counts=={c:r and r['visible_samples'] for c,r in gaps[ref]['measurement'].items()}
            attached.append(dict(ref=ref,counts=counts))
        result.append(dict(turn=int(f.stem),attached=attached,paths=paths,calls=[c['function']['name'] for c in calls]))
    return dict(frames=len(gaps),seconds=sum(e['seconds'] for e in gaps.values()),turns=result)

if __name__=='__main__':print(json.dumps({t:audit(t) for t in sys.argv[1:]},indent=2))
