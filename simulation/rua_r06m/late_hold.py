"""Independent S008: distinguish caller contract, worker recontact, unknown isolation."""
import ast
import json
from hashlib import sha256
import numpy as np
from .late_review import inspect, out
from .cue_audit import items

def review():
    root=out.parent/'I01-R06PACK8/R06S008/b6eefc639fd749039e82f492936a6d8f'
    logs=list(items(next(root.glob('?'*32+'.jsonl'))))
    ops=list(items(root/'control/audit.jsonl'))
    hold=ops[-1]
    ex=hold['receipt']['execution']
    assert hold['receipt']['status']=='unknown' and hold['receipt']['stop_confirmed'] is None
    assert hold['action']=='carry' and set(hold['cmd'])=={'xyz','quat','hold_steps'}
    assert all(x['receipt']['status']=='segment_finished' for x in ops[:-1])
    dispatch=[e for e in logs if e['kind']=='dispatch']
    assert [x['execution'] for x in dispatch]==[x['receipt']['execution'] for x in ops[1:]]
    assert all(x['cmd']==y['cmd'] for x,y in zip(dispatch,ops[1:],strict=True))
    ack,=[e for e in logs if e['kind']=='unverified_ack']
    assert ack['execution']==ex and logs.index(ack)>logs.index(dispatch[-1])
    assert logs[-1]['locked'] and logs[-1]['unknown']
    refusal,=[e for e in logs if e['kind']=='refused']
    response=lambda t:json.loads((root/f'{t}.response').read_bytes())['choices'][0]['message']
    choice,=response(41)['tool_calls']
    assert choice['function']['name']=='gripper'
    args=json.loads(choice['function']['arguments'])
    assert args==dict(command='open',release_continuity='supported_open')
    wire=json.loads((root/'42.wire').read_bytes())
    echoed,=[m for m in wire['messages'] if m.get('tool_call_id')==choice['id']]
    assert json.loads(echoed['content'])['reason']==refusal['reason']
    src=out.parents[1]/'R05M-sources/3da9f219/simulation/r01_a11_guard.py'
    # Same reserve function as the frozen worker. No dispatch or body methods here.
    methods=[n for n in ast.parse(src.read_bytes()).body if (isinstance(n,ast.FunctionDef) and n.name=='reserve') or (isinstance(n,ast.Assign) and ast.unparse(n.targets[0])=='EXT')]
    env={}
    exec(compile(ast.Module(methods,type_ignores=[]),'original-reserve','exec'),env)
    cmd=dict(grip=-1,release_continuity=args['release_continuity'])
    try:env['reserve'](cmd)
    except ValueError as exc:assert str(exc)==refusal['reason']
    else:raise AssertionError('missing field accepted')
    n=env['reserve'](dict(cmd,release_control='zero_increment'))
    rows=[x for x in items(root/'evaluation/a11.jsonl') if x['key'][0]==ex]
    assert [r['index'] for r in rows]==[[j,k] for j in range(1,5) for k in range(1,26)]+[[4,26]]
    supported=[1 in x['objects']['19']['links'] for x in rows]
    patches=[x for x in rows if 1 not in x['objects']['19']['links']]
    first=next(i for i,v in enumerate(supported) if not v)
    back=next(i for i in range(first+1,len(rows)) if supported[i])
    assert rows[back]['index']==hold['receipt']['first']['sample']
    xyz=np.array([x['objects']['19']['xyz'] for x in rows])
    rel=np.array([x['objects']['19']['rel'] for x in rows])
    gap=np.array([x['objects']['19']['clearance'] for x in rows])*1000
    report=dict(execution=ex,requested=hold['cmd']['hold_steps'],actual=hold['receipt']['steps'],
                received_args=args,reason=refusal['reason'],followup=response(42)['content'],
                source_sha=sha256(src.read_bytes()).hexdigest(),corrected_field_reserve_only=n,
                sample_count=len(rows),no_table_count=len(patches),first_no_table=rows[first]['index'],
                return_to_table=rows[back]['index'],bracket_s=rows[back]['time']-rows[first]['time'],
                min_max_gap_mm=[gap.min(),gap.max()],xyz_span_mm=(np.ptp(xyz,axis=0)*1000).tolist(),
                relative_max_delta_mm=float(np.linalg.norm(rel-rel[0],axis=1).max()*1000),
                paired_samples=sum({(g-14)//2 for g,b,ok in r['fingers'] if b==19 and ok}=={0,1} for r in rows),
                errors=hold['errors'],last_receipt=hold['receipt'],last_event=logs[-1],
                next_dispatches=sum(x['kind']=='dispatch' for x in logs[logs.index(ack)+1:]),
                last_tools=[t['function']['name'] for t in json.loads((root/'44.wire').read_bytes())['tools']],
                final=response(44)['content'])
    (out/'hold.json').write_text(json.dumps(report,indent=2))
    print('return to table',report['bracket_s'],report['min_max_gap_mm'],report['paired_samples'])

if __name__=='__main__':
    review()
    inspect(8,unknown=True)
