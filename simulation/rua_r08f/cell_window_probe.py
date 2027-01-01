"""OF120#16 only: local template/token-count endpoints, no new generation."""
from hashlib import sha256
from pathlib import Path
from copy import deepcopy
import json

from .desktop import adapt, hashes
from .cell_view import project
from .journal import project as journal


def probe():
    folder=Path('rua_r08f/OF120')
    raw={k:v for v,k in [x.split('  ',1) for x in (folder/'originals.sha256').read_text().splitlines()]}
    run=Path('runs')/json.loads((folder/'report.json').read_bytes())['run']
    def check(path):
        b=path.read_bytes()
        assert sha256(b).hexdigest()==raw[str(path)]
        return json.loads(b)
    old=check(Path('runs/r08-jobs/R08OF120/requests/16.log'))
    q=check(run/'16.request.json')
    assert not old['submitted'] and old['terminal']=='context_limit'
    hist=check(run/'history.json')
    refs={m['tool_call_id']:json.loads(m['content']) for m in hist if m['role']=='tool'}
    for cmd in check(run/'events.json')['calls']:
        if cmd['tool']=='workspace':
            for kid in cmd['result']['components']:
                refs[kid['id']]=kid['result']
    baseline=deepcopy((hist,refs))
    raw_messages=journal(hist,refs)
    assert raw_messages==q['messages']
    methods=[]
    for mode in ('original','alias','native','index'):
        ms=raw_messages if mode=='original' else project(raw_messages,refs,mode=mode)
        wire,account=adapt(dict(q,messages=ms))
        if mode=='original':
            assert account['expected']==old['expected']
        assert ms[-1]==raw_messages[-1] and len(ms)==len(raw_messages)
        assert [m for m in ms if m['role']=='assistant']==[m for m in raw_messages if m['role']=='assistant']
        assert all(y in old['image_sha'] for y in account['image_sha'])
        assert hashes(ms)[-4:]==old['image_sha'][-4:]
        last=json.loads(ms[-2]['content'])
        assert last['components'][0]['result']['uncommitted']['text']==json.loads(raw_messages[-2]['content'])[
            'components'][0]['result']['uncommitted']['text']
        methods.append(dict(method=mode,input=account['expected'],photos=len(account['image_sha']),
                            remaining=wire['max_tokens'] if wire else None))
    assert baseline==(hist,refs)
    return dict(original=old['input_sha'],run=run.name,turn=16,results=methods,new_generations=0,physics=0)


if __name__=='__main__':
    print(json.dumps(probe(),indent=1))
