"""Exit-only verification. Read sensor / memory archives at the original turn, never move."""
import json, hashlib, sys, tempfile, shutil, base64
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from rua_r07c.test_read_join import session


def rows(path):
    return list(map(json.loads,path.read_bytes().splitlines()))


def check(n):
    folder=Path(__file__).parent/'results'/f'R07S{n}'
    root=Path('runs')/json.loads((folder/'session_cost.json').read_bytes())['run']
    events=rows(next(root.glob('?'*32+'.jsonl')))
    assert events[-1]['kind']=='end' and not events[-1]['unknown']
    published={r['step']:r['ns'] for r in rows(root/'clock.jsonl') if r['kind']=='publish'}
    controls={r['receipt']['execution']:r for r in rows(root/'control/audit.jsonl')}
    windows={x['call_id']:x for x in events if x['kind']=='latest_window'}
    receipts={}
    calls=[]
    for e in events:
        if e['kind']=='preflight':
            t=e['turn']
            wire=(root/f'{t}.wire').read_bytes()
            assert hashlib.sha256(wire).hexdigest()==e['wire']
            for m in json.loads(wire)['messages']:
                if m['role']=='tool':
                    receipts.setdefault(m['tool_call_id'],[]).append((t,json.loads(m['content'])))
        if e['kind']=='gallery_prepared':
            for row in e['sources']:
                w=windows[row['producer']['call_id']]
                a=controls[w['execution']]
                assert a['start']<row['key']<=a['end'] and w['task']==row['producer']['task']
                capture,=[c for c in w['capture_records'] if c['step']==row['key']]
                assert capture['capture_ns']==row['capture_ns'] and capture['evidence']==row['evidence']
            calls.append((t,e['call_id'],e['grid']['image_sha256'],len(e['sources'])))
    for t,cid,h,_ in calls:
        assert any(i==t+1 and value.get('image_sha256')==h for i,value in receipts.get(cid,[]))
        wire=json.loads((root/f'{t+1}.wire').read_bytes())
        assert any(hashlib.sha256(base64.b64decode(part['image_url']['url'].split(',')[1])).hexdigest()==h
                   for m in wire['messages'] if m['role']=='user' and isinstance(m['content'],list)
                   for part in m['content'] if part.get('type')=='image_url')
    tests=[]
    for turn in json.loads((folder/'read_cost.json').read_bytes())['archive_text_candidates']:
        cutoff,=[e['wall_ns'] for e in events if e['kind']=='preflight' and e['turn']==turn]
        q=json.loads((root/f'{turn}.response').read_bytes())['choices'][0]
        with tempfile.TemporaryDirectory() as tmp:
            s=session()
            s.arm=SimpleNamespace(run=Path(tmp)/root.name)
            s.arm.run.mkdir()
            s.seen=set()
            s.source='archive'
            s.event=lambda *a,**kw:None
            s.memory_path=Path('runs/r07-memory')/f'S{n}.jsonl'
            assert s.memory_path.read_bytes()==b''
            for step,stamp in published.items():
                if stamp<=cutoff:
                    p=root/f'r05-frame-{step}.npz'
                    shutil.copyfile(p,s.arm.run/p.name)
            result=[]
            with patch('rua_r07cm.gallery.monotonic_ns',return_value=cutoff):
                for cid,name,args in s.parse_calls(q,None,spatial=True):
                    if name in ('experience','read_body_state'):
                        result.append('parse_only:'+name)
                        continue
                    assert name in ('query_memory','sensor_history')
                    r=s.actor(cid,name,args)
                    result.append([name,r['status'],r.get('reason'),r.get('steps')])
            tests.append([turn,result])
    return dict(case=n,original_galleries=len(calls),bound_tiles=sum(x[-1] for x in calls),
                candidate_offline=tests)


if __name__=='__main__':
    print(json.dumps([check(i) for i in range(221,225)],indent=2))
