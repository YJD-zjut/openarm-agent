"""Independent per-close object and gripper timeline including empty attempts."""
import json,sys
from pathlib import Path
from rua_r06.reconcile import check,lines
from rua_r05.placement_windows import partition,placement,verify_boxes


def audit(root):
    ev=lines(next(root.glob('?'*32+'.jsonl')))
    check(ev[-1]['kind']=='end','not terminal')
    verify_boxes(root/'actual.xml','R05W')
    goals=[e for e in ev if e['kind'] in ('current_user_task','research_followup')]
    signals=Path(__file__).with_name('signal_task.txt')
    protocol=signals.parent.parent/'rua_r05/protocol'
    allowed=[[signals],[signals.with_name('draft_task.txt')],[protocol/'R05S005.txt'],[protocol/'R05S005.txt',protocol/'R05S003.txt']]
    check([g['task'] for g in goals] in [[p.read_text().strip() for p in a] for a in allowed],'binding')
    split=len(ev) if len(goals)==1 else ev.index(goals[1])
    windows=partition(lines(root/'evaluation/a11.jsonl'),ev[:split],ev[split:])
    observations=[]
    for i,goal in enumerate(goals):
        events=ev[:split] if i==0 else ev[split:]
        observations.extend(measure(ev,events,windows[i],goal['id'],(19,21)[i]))
    return dict(run=root.name,attempts=observations,end=ev[-1],
                scope='Measured subwindows only, including unknown tails. No task verdicts or training labels.')


def measure(ev,events,rows,goal,body):
    actions=[e for e in events if e['kind']=='dispatch']
    index={e['execution']:i for i,e in enumerate(actions)}
    closing=[e['execution'] for e in actions if e['cmd'].get('grip')==1]
    result=[]
    for i,key in enumerate(closing):
        j=next(j for j,x in enumerate(rows) if x['key'][0]==key)
        stop=next((j for j,x in enumerate(rows) if x['key'][0] in closing[i+1:]),len(rows))
        check(j>0 and rows[j-1]['terminal'],'no anchor')
        span=rows[j-1:stop]
        duration=[x for x in span if x['key'][0]==key]
        op=actions[index[key]]
        event=next(e for e in ev if e['id']==key)
        decision=next(e for e in ev if e['id']==event['decision'])
        c=decision['intent']['call_id']
        boundary,=[e for e in ev if e['kind']=='receipt' and e['call_id']==c]
        receipt=boundary['result']
        check(receipt['execution']==key,'receipt')
        result.append(dict(goal=goal,body=body,execution=key,command=op['cmd'],tcp_start=span[0]['tcp'],
            samples=len(duration),target_contact_samples=sum(any(b==body for _,b,_ in x['fingers']) for x in duration),
            contact_checks=(receipt.get('body') or {}).get('contact_checks'),status=receipt['status'],
            until_next_close_or_task_boundary=placement(span,body)))
    return result


if __name__=='__main__':print(json.dumps(audit(Path(sys.argv[1])),indent=2,allow_nan=False))
