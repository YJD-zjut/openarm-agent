"""Verify second-task exposure, not attention, intent or decision quality."""
import json,sys
from pathlib import Path
from hashlib import sha256
from rua_r05.signal_history import check,one

def audit(root):
    events=list(map(json.loads,one(root.glob('?'*32+'.jsonl')).open()))
    idx=one(i for i,t in enumerate(events) if t['kind']=='research_followup')
    executions={}
    result=[]
    for t in events[idx:]:
        if t['kind']=='dispatch':
            executions[n]=t['execution']
        if t['kind']!='preflight':continue
        n=t['turn']
        raw=(root/f'{n}.wire').read_bytes()
        check(sha256(raw).hexdigest()==t['wire'],'input')
        w=json.loads(raw)
        text=w['messages'][2]['content']
        if not isinstance(text,str):text=''
        m=json.loads((root/f'{n}.response').read_bytes())['choices'][0]['message']
        result.append(dict(turn=n,projection=text.split(' ')[1] if text.startswith('Historical ') else None,
            prior_dispatch_turns_in_archive=[k for k,v in executions.items() if v in text],
            recall_available=any(a['function']['name']=='recall' for a in w.get('tools',[])),
            calls=[c['function']['name'] for c in (m.get('tool_calls') or [])]))
    return result
if __name__=='__main__':print(json.dumps(audit(Path(sys.argv[1])),indent=2))
