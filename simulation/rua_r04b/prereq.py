"""Prefix identity, handoff permissions and total/remaining offsets. Read only."""
import hashlib,json,sys
from pathlib import Path
from rua_r04a.panda_files import archive
base=Path(sys.argv[1])/'r03c_data'
def path(t):return base/f'R04S{t}'
def lines(t,name):
    p=path(t)
    raw=(p/name).read_bytes()
    assert hashlib.sha256(raw).hexdigest()==json.loads((p/'files.json').read_bytes())[name]
    return raw.splitlines()
def events(t):
    return list(map(json.loads,lines(t,next(path(t).glob('?'*32+'.jsonl')).name)))
for child,parent,k in ((251,214,116),(252,145,109),(230,104,189)):
    trace=lines(child,'evaluation/trace.jsonl')
    assert trace==lines(parent,'evaluation/trace.jsonl')[:len(trace)]
    e=events(child)
    dispatch=[r['execution'] for r in e if r['kind']=='dispatch']
    receipts={r['call_id']:r['result'] for r in e if r['kind']=='receipt'}
    print(child,parent,len(trace),len(dispatch),e[-1]['unknown'])
    if child==230:
        proofs=[r for r in e if r['kind']=='workspace_prefix']
        assert [r['steps'] for r in proofs]==[64,118,172,189]
        for i,(execution,r) in enumerate(zip(dispatch,proofs,strict=True)):
            components=receipts[f'control{i}']['components']
            statuses=[c['status'] for c in components]
            assert statuses==(['read','partial'] if i<3 else ['read','motion_completed','read'])
            assert r['composition']['execution_ids']==[execution]
            print(r['steps'],statuses,r['composition']['execution_summary'])
        continue
    phase,=[r for r in e if r['kind']=='phase_check']
    assert k==phase['steps']
    audit=list(map(json.loads,lines(child,'control/audit.jsonl')))
    assert phase['proof'] in [r.get('table_phases') for r in audit]
    assert phase['proof']['terminal_position'] and phase['proof']['dispatch_table']==(child==252)
    after=[r for r in e[e.index(phase):] if r['kind']=='dispatch']
    print(phase['proof'],len(after))
    if child==251:
        assert not after and receipts['read']['status']=='read' and len(trace)==k
        assert any(r['kind']=='preflight_only' for r in e)
    else:
        assert len(after)==3 and len(trace)==143
        assert all(receipts[c]['status']=='motion_completed' for c in ('open','away','tail'))
for t in (247,248):
    p=path(t)
    _,n,wire,_=archive(p)
    w=wire(n)
    system,goal,body=w['messages']
    origin=json.loads(system['content'][system['content'].index('{"lift_tcp"'):])['lift_tcp'][0]
    current=json.loads(body['content'][0]['text'])['eef'][0]
    f,=[x['function'] for x in w['tools'] if x['function']['name']=='shift_world']
    assert 'total world offset from original lift' in f['description']
    choice=json.loads((p/f'{n}.response').read_bytes())['choices'][0]['message']['tool_calls'][0]
    actual=json.loads(choice['function']['arguments'])['delta_m'][0]
    print(t,dict(origin=origin,current=current,request=actual,vs_total_mm=(actual-.03)*1000,
        vs_remaining_mm=(actual-(origin+.03-current))*1000))
