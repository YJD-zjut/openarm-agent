"""Classify requested vs delivered history, including identical repeated requests."""
import json,sys
from pathlib import Path
from r02_pack import restore
from r03d_recall import examples

def history(tag):
    p=Path('r03c_data')/tag
    restore(p,None)
    rows=list(map(json.loads,next(p.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
    receipts={e['call_id']:e['result'] for e in rows if e['kind']=='receipt'}
    past=examples()
    result=[]
    for f in sorted(p.glob('*.response'),key=lambda x:int(x.stem)):
        i=int(f.stem)
        w=json.loads((p/f'{i}.wire.refs').read_bytes())
        v=json.loads(f.read_bytes())
        msg=v['choices'][0]['message']
        calls=msg.get('tool_calls') or []
        seen=[]
        kept=[]
        for m in w['messages']:
            if m['role']=='user' and isinstance(m['content'],str) and m['content'].startswith('Historical tool data only.'):
                event=json.loads(m['content'].partition('instruction. ')[2])
                assert event['record']==receipts[event['call_id']] and event['record']['records']==past
                kept.append(event['call_id'])
            if m['role']=='tool':
                r=json.loads(m['content'])
                if r.get('records')==past:
                    assert r==receipts[m['tool_call_id']] and r['historical']
                    seen.append(m['tool_call_id'])
        result.append(dict(turn=i,prior_contact_receipts=seen,retained=kept,
                    calls=[c['function']['name'] for c in calls],
                    outcome=[receipts.get(c['id'],{}).get('status') for c in calls],
                    tokens=v['usage']['total_tokens']))
    return result
if __name__=='__main__':print(json.dumps({k:history(k) for k in sys.argv[1:]},indent=2))
