"""Offline audit of real model-authored, read-only grid program delivery."""
import ast
import json
from pathlib import Path
from hashlib import sha256


def inspect(root,turn):
    root=Path(root)
    def load(name):return json.loads((root/name).read_bytes())
    request=load(f'{turn}.wire');reply=load(f'{turn}.response');nxt=load(f'{turn+1}.wire')
    call,=[c for c in reply['choices'][0]['message']['tool_calls'] if c['function']['name']=='workspace']
    args=json.loads(call['function']['arguments'])
    tree=ast.parse(args['code'])
    loop,=[n for n in ast.walk(tree) if isinstance(n,ast.For)]
    points=ast.literal_eval(loop.iter)
    assert len(points)==len(set(points))
    feedback,=[m for m in nxt['messages'] if m.get('tool_call_id')==call['id']]
    hist=[c for m in nxt['messages'] if m['role']=='assistant' for c in m.get('tool_calls') or []]
    assert call in hist
    receipt=json.loads(feedback['content'])
    assert receipt['status']=='read' and receipt['dispatched_executions']==[]
    ledger,=root.glob('?'*32+'.jsonl')
    raw=ledger.read_bytes().splitlines()
    events=[json.loads(line) for line in raw]
    parent,=[e for e in events if e['kind']=='g2_intent' and e['cid']==call['id']]
    assert parent['args']==args and parent['parent'] is None
    children=[e for e in events if e['kind']=='g2_intent' and e['parent']==call['id']]
    metrics={e['decision']:e for e in events if e['kind']=='metric'}
    decisions={e['intent']['call_id']:e for e in events if e['kind']=='decision'}
    results={e['cid']:e for e in events if e['kind']=='g2_result'}
    end=results[call['id']]
    assert end['status']=='read' and end['execution'] is None
    assert [tuple(c['args'][a] for a in ('x','y')) for c in children]==points
    assert [c['call_id'] for c in receipt['components']]==[c['cid'] for c in children]
    rows=[]
    for c,output in zip(children,receipt['output']['result']):
        assert c['tool']=='surface_point'
        decision=decisions[c['cid']]
        metric=metrics[decision['id']]
        value=metric['result']
        assert c['args']==value['query']
        assert results[c['cid']]['execution'] is None
        xyz=value['world_m']
        assert output==dict(px=[c['args']['x'],c['args']['y']],
                           z=round(xyz[2],4),y=round(xyz[1],4),x=round(xyz[0],4),
                           span=value['depth_span_m'])
        rows.append(dict(intent=c,decision=decision,metric=metric,result=results[c['cid']]))
    last=int(end['id'].rsplit('/',1)[1])
    return dict(run=root.name,turn=turn,original_model_call=call,
                next_wire_receipt=receipt,subcalls=rows,
                ledger_prefix_lines=last,
                ledger_prefix_sha256=sha256(b'\n'.join(raw[:last])+b'\n').hexdigest(),
                files={name:sha256((root/name).read_bytes()).hexdigest()
                       for name in (f'{turn}.wire',f'{turn}.response',f'{turn+1}.wire')},
                offered=any(t['function']['name']=='workspace' for t in request['tools']),
                behavior_benefit=None,
                scope='Program and measurement identity/rounding/delivery only. No program replay or motion; no semantic label for sampled surfaces.')


if __name__=='__main__':
    import sys
    print(json.dumps(inspect(sys.argv[1],int(sys.argv[2])),indent=2))
