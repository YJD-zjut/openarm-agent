"""Offline compact history receipt audit. Never import the independent object evaluator online."""
import json,sys
from pathlib import Path


def project(root):
    ledger=list(map(json.loads,next(root.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
    intents={e['cid']:e for e in ledger if e['kind']=='g2_intent'}
    original={e['call_id']:e['result'] for e in ledger if e['kind']=='receipt'}
    tasks={}
    effects=[]
    for row in ledger:
        if row['kind'] in ('current_user_task','research_followup'):
            active=row
            tasks[row['id']]=[]
        if row['kind']=='effect':
            effects.append(row['execution'])
        if row['kind']!='preflight':continue
        n=row['turn']
        wire=json.loads((root/f'{n}.wire').read_bytes())
        msg=wire['messages']
        header=msg[1]['content']
        content='\n'.join(str(m['content']) for m in msg if m['role']=='user')
        current=active['task'] in header and active['id'] in header
        receipt_ids=[m['tool_call_id'] for m in msg if m['role']=='tool']
        listed=[ref for ref in effects if ref in content]
        titles=[m['content'] for m in msg if m['role']=='user' and isinstance(m['content'],str)
                and m['content'].startswith('Historical references (not active instructions).')]
        detail=[]
        for t in titles:
            try:
                index,_=json.JSONDecoder().raw_decode(t[t.index('['):])
            except (ValueError,TypeError):continue
            for item in index:
                if 'historical_boundary_only' in item and item.get('execution') in effects:
                    detail.append(item['execution'])
        tasks[active['id']].append(dict(turn=n,goal_in_header=current,total_prior=len(effects),
            references=len(listed),measured_boundaries=len(detail),prior_boundary=effects[-1] if effects else None,
            last_in_directory=bool(effects and effects[-1] in detail),history_note='Active goal received at original message index' in content,
            raw_receipts=len(receipt_ids)))
    failures=[]
    for p in sorted(root.glob('*.response'),key=lambda p:int(p.stem)):
        turn=int(p.stem)
        calls=json.loads(p.read_bytes())['choices'][0]['message'].get('tool_calls') or []
        rejected=[c for c in calls if intents.get(c['id'],{}).get('tool')=='invalid_batch']
        if rejected:
            follow=root/f'{turn+1}.wire'
            next_wire=json.loads(follow.read_bytes())['messages'] if follow.exists() else []
            returned={m['tool_call_id']:json.loads(m['content']) for m in next_wire if m['role']=='tool'}
            actual=[returned.get(c['id']) for c in rejected]
            failures.append(dict(turn=turn,next_wire_errors=[(r or {}).get('output',{}).get('error') for r in actual],tools=[c['function']['name'] for c in rejected],
                parsed=[intents[c['id']]['args'] for c in rejected],
                feedback=[original.get(c['id']) for c in rejected]))
    return dict(tasks=tasks,rejected=failures)

if __name__=='__main__':print(json.dumps(project(Path(sys.argv[1])),indent=2))
