"""Collect a closed Panda run with native auditors. No model, control or replay."""
from pathlib import Path
from collections import Counter
from hashlib import sha256
import json
from rua_r05.checkpoint import read as checkpoint
from rua_r05.exchanges import audit as exchanges
from rua_r05.optional_audit import audit as optional
from rua_r05.closure_status import inspect as closure_status


def collect(root):
    root=Path(root)
    path,=root.glob('?'*32+'.jsonl')
    raw=path.read_bytes()
    events=list(map(json.loads,raw.splitlines()))
    if not raw.endswith(b'\n') or not events or events[-1]['kind']!='end':
        raise ValueError('episode not closed; leave the live run untouched')
    numbers=sorted(int(p.stem) for p in root.glob('*.response') if p.stem.isdecimal())
    if numbers!=list(range(1,len(numbers)+1)):raise ValueError('root response gap')
    cost=Counter();tools=Counter();replies=[]
    digests={path.name:sha256(raw).hexdigest()}
    for n in numbers:
        wire=root/f'{n}.wire'
        response=root/f'{n}.response'
        for p in (wire,response):digests[p.name]=sha256(p.read_bytes()).hexdigest()
        v=json.loads(response.read_bytes());usage=v['usage']
        if usage['prompt_tokens']+usage['completion_tokens']!=usage['total_tokens']:
            raise ValueError('provider usage mismatch')
        cost.update({k:usage[k] for k in ('prompt_tokens','completion_tokens','total_tokens')})
        message=v['choices'][0]['message']
        calls=message.get('tool_calls') or []
        tools.update(c['function']['name'] for c in calls)
        if not calls:replies.append(dict(turn=n,content=message.get('content')))
    delegated=[]
    for p in root.glob('**/*.response'):
        if p.parent==root:continue
        v=json.loads(p.read_bytes())
        delegated.append(dict(path=str(p.relative_to(root)),
                             usage=v.get('usage'),sha256=sha256(p.read_bytes()).hexdigest()))
    checks={}
    for name,fn in [('physical_checkpoint',checkpoint),
                    ('native_feedback',lambda p:exchanges(p,'Panda')),
                    ('optional_tool_use',optional)]:
        try:checks[name]=dict(status='collected',result=fn(root))
        except (OSError,ValueError,KeyError,TypeError,IndexError) as e:
            checks[name]=dict(status='unresolved',error=str(e))
    return dict(run=root.name,end=events[-1],closure=closure_status(events),root_responses=len(numbers),
                root_requests=len([p for p in root.glob('*.wire') if p.stem.isdecimal()]),
                root_usage=dict(cost),delegated_responses=delegated,
                tools=dict(tools),terminal_model_messages=replies,
                checks=checks,input_sha256=digests,
                task_success=None,learning_eligibility=None,
                scope='Closed-run cost and native evidence collection only; physical outcomes require task-window evaluation and independent review.')


if __name__=='__main__':
    import sys
    result=collect(sys.argv[1])
    if len(sys.argv)>2:
        with Path(sys.argv[2]).open('x') as out:
            json.dump(result,out,indent=2,allow_nan=False)
    else:
        print(json.dumps(result,indent=2,allow_nan=False))
