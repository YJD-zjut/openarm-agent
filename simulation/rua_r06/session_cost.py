"""Post-exit trial costs and actual discovery opportunities. Never a task score."""
import json
import sys
from pathlib import Path
from hashlib import sha256
from collections import Counter
from rua_r06.reconcile import check,lines


def measure(root):
    ledger=lines(next(root.glob('?'*32+'.jsonl')))
    check(ledger[-1]['kind']=='end','not closed')
    return dict(received(root,ledger),unknown=ledger[-1]['unknown'],
                first_timed_event_to_end_s=(ledger[-1]['wall_ns']-next(e['wall_ns'] for e in ledger if 'wall_ns' in e))/1e9)


def received(root,ledger):
    """Complete, charged requests only. Caller must separately account for any open tail."""
    totals=Counter()
    costs={}
    reads=[]
    goal=None
    isolated=False
    turn=0
    pending=None
    delivered=False
    for e in ledger:
        kind=e['kind']
        if kind in ('research_followup','current_user_task'):
            goal=e['id']
        if kind=='isolated':
            isolated=True
        if kind=='preflight':
            turn+=1
            check(pending is None and goal and e['turn']==turn and e['spent']==totals['total'],'preflight')
            raw=(root/f'{turn}.wire').read_bytes()
            check(sha256(raw).hexdigest()==e['wire'],'wire hash')
            wire=json.loads(raw)
            result=json.loads((root/f'{turn}.response').read_bytes())
            usage=result['usage']
            timings=result['timings']
            check(usage['prompt_tokens']==e.get('expected',e['flat'])==timings['prompt_n']+timings['cache_n']
                  and usage['total_tokens']==e.get('expected',e['flat'])+usage['completion_tokens'],'usage')
            tools=[t['function'] for t in wire['tools'] if t['function']['name']=='query_memory']
            check(len(tools)<=1,'ambiguous catalogue')
            message=result['choices'][0]['message']
            for call in message.get('tool_calls') or []:
                if call['function']['name'] in ('query_memory','remember_experience'):
                    reads.append(dict(turn=turn,call=call['id'],operation=call['function']['name']))
            part=costs.setdefault((goal,isolated),Counter())
            numbers=dict(requests=1,generated=usage['completion_tokens'],total=usage['total_tokens'],
                         cached=timings['cache_n'],fresh=timings['prompt_n'],
                         offered=int(bool(tools)),catalogue=int(bool(tools and
                             'Declared operation tags: release (2).' in tools[0]['description'])))
            totals.update(numbers)
            part.update(numbers)
            pending=e['wire']
            delivered=False
        if kind=='delivery':
            check(not delivered and pending and pending==e['wire'] and e['accepted_response'] is True,'delivery')
            delivered=True
        if kind=='charge':
            check(pending and delivered and e['turn']==turn and e['spent']==totals['total']
                  and e['status']==200,'charge')
            pending=None
    check(pending is None and turn>0 and len(list(root.glob('[0-9]*.response')))==turn,'coverage')
    audit=lines(root/'control/audit.jsonl')
    check(audit[0]['action']=='reset' and all(a['end']==b['start'] for a,b in zip(audit,audit[1:])),'steps')
    return dict(run=root.name,main=totals,by_phase=[dict(goal=g,isolated=i,**s)
                for (g,i),s in costs.items()],memory_calls=reads,
                control_steps_including_reset=audit[-1]['end'],
                scope='Main model only. Tool exposure and call selection are not evidence of adoption.')


if __name__=='__main__':
    print(json.dumps(measure(Path(sys.argv[1])),indent=2,allow_nan=False))
