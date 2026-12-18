"""Offline only: distinguish generated predictions, delivered messages, actual commands."""
import json,sys
from pathlib import Path

def audit(tag):
    root=Path('r03c_data')/tag
    events=list(map(json.loads,next(root.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
    replies={e['call_id']:e['result'] for e in events if e['kind']=='receipt'}
    sent={}
    out=[]
    for path in sorted(root.glob('*.response'),key=lambda x:int(x.stem)):
        turn=int(path.stem)
        for m in json.loads((root/f'{turn}.wire.refs').read_bytes())['messages']:
            if m['role']!='tool':continue
            cid=m['tool_call_id']
            v=json.loads(m['content'])
            if 'prediction' in v and v.get('ref') and v['prediction']==replies[cid]['prediction']:
                sent.setdefault(v['ref'],dict(turn=turn,end=v['prediction'].get('end'),peak=v['prediction'].get('peak')))
        for c in json.loads(path.read_bytes())['choices'][0]['message'].get('tool_calls') or []:
            name=c['function']['name']
            if name not in ('execute_plan','follow_plan','move'):continue
            a=json.loads(c['function']['arguments'])
            reply=replies.get(c['id'],{})
            out.append(dict(turn=turn,name=name,args=a,first_exact_delivery=sent.get(a.get('ref')),
                            status=reply.get('status'),error=reply.get('output',{}).get('error'),
                            execution=reply.get('execution')))
    return out

if __name__=='__main__':print(json.dumps({tag:audit(tag) for tag in sys.argv[1:]},indent=2))
