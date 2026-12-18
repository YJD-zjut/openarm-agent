"""Offline check of model-visible receipts and proposal delivery."""
import json
from pathlib import Path
from r02e_audit import verify
def check(tag):
    root=Path('r03c_data')/tag
    verify(root)
    log=[json.loads(l) for l in next(root.glob('?'*32+'.jsonl')).read_bytes().splitlines()]
    receipts={r['call_id']:r['result'] for r in log if r['kind']=='receipt'}
    seen=set()
    for f in sorted(root.glob('*.wire.refs'),key=lambda p:int(p.name.split('.')[0])):
        for msg in json.loads(f.read_bytes())['messages']:
            if msg['role']!='tool':continue
            k=msg['tool_call_id']
            if k in seen:continue
            r=json.loads(msg['content'])
            x=r.get('receipt',r)
            if 'grip_site_velocity_world_m_s' in x.get('body',{}):
                b=x['body']
                assert b==receipts[k]['body']
                print(tag,f.stem,k,b['steps'],b['time'],b['grip_site_velocity_world_m_s'])
            if 'overlap_location' in x.get('prediction',{}):
                a=x['prediction']['overlap_location']
                assert a==receipts[k]['prediction']['overlap_location']
                print(tag,f.stem,k,x['ref'],a['palm'],a['finger'])
            seen.add(k)
    print(tag,'unique tool replies',len(seen),'recorded',len(receipts))
if __name__=='__main__':
    import sys
    for t in sys.argv[1:]:check(t)
