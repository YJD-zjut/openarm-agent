"""Original exchanges indexed for later review, never promoted to learning labels."""
import json,sys,hashlib
from pathlib import Path
from rua_r06.reconcile import lines,check
from rua_r05.experience_source import delivered


def index(root):
    events=lines(next(root.glob('?'*32+'.jsonl')))
    check(events[-1]['kind']=='end','nonterminal')
    dispatches={e['execution']:e for e in events if e['kind']=='dispatch'}
    intents={e['intent']['call_id']:e for e in events if e['kind']=='decision' and 'call_id' in e.get('intent',{})}
    goal=None;goals={}
    for e in events:
        if e['kind'] in ('current_user_task','research_followup'):goal=e['id']
        if e['kind']=='decision':goals[e['id']]=goal
    rows=[];not_delivered=[]
    for path in sorted(root.glob('*.response'),key=lambda p:int(p.stem)):
        turn=int(path.stem)
        msg=json.loads(path.read_bytes())['choices'][0]['message']
        calls=msg.get('tool_calls') or []
        for call in calls:
            cid=call['id']
            if not (root/f'{turn+1}.wire').exists():
                not_delivered.append(dict(turn=turn,call_id=cid,reason='no next input'))
                continue
            try:value,conditions,source=delivered(root,turn,cid)
            except ValueError as error:
                not_delivered.append(dict(turn=turn,call_id=cid,reason=str(error)))
                continue
            decision=intents.get(cid)
            receipts=[e for e in events if e['kind']=='receipt' and e['call_id']==cid]
            ex=[r['result'].get('execution') for r in receipts if r['result'].get('execution')]
            rows.append(dict(turn=turn,call_id=cid,tool=call['function']['name'],
                goal=goals.get(decision['id']) if decision else None,
                decision=decision['id'] if decision else None,
                execution_refs=ex,dispatches=[dispatches[k] for k in ex if k in dispatches],
                source=source,conditions=conditions,
                exchange_sha256=hashlib.sha256(json.dumps(value,sort_keys=True,allow_nan=False).encode()).hexdigest(),
                applicability=None,supervision=None))
    return dict(run=root.name,terminal=events[-1],exchanges=rows,unresolved_delivery=not_delivered,
        scope='Source hashes and accepted next-input exchanges only. Tool reports and model accounts remain unverified. No success labels, behavioral preferences, automatic memory import or training permission.')


if __name__=='__main__':print(json.dumps(index(Path(sys.argv[1])),indent=2,allow_nan=False))
