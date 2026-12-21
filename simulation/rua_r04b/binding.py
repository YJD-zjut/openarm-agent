"""Read-only delivery counterfactuals and recovery chain. Never re-inject."""
from pathlib import Path
import tempfile,json,os,sys
from rua_r04a.reconcile import read,catalog,classify

j=Path(os.environ['R04_OUTPUT']).parent
p=Path(sys.argv[1])/(j/'R04M-RB16D/log').read_text().split()[1]
index=catalog(j/'R04M-SVC14G3/server')
def call(i):
    req,rep=[read(p/f'{i}.{s}.json') for s in ('request','response')]
    assert classify(index,req,rep)=='received_model_reply'
    c,=rep['choices'][0]['message']['tool_calls']
    result=[m for m in read(p/f'{i+1}.request.json')['messages'] if m.get('tool_call_id')==c['id']]
    assert len(result)==1
    return json.loads(c['function']['arguments']),json.loads(result[0]['content'])
a,b=call(26)
c,d=call(27)
op=read(p/'operations.json')[-1]
assert a['fit_wrist'] and b['options'][0]['extra_inspection_move']
assert b['options'][0]['preview_id']==c['preview_id'] and c==op['intent']==d['intent']
assert op['attempt_id']==d['attempt_id'] and op['observation_before']==a['snapshot_id']==d['observation_before']
assert d['status']=='completed' and not d['partial']
print(a,b,c,d['attempt_id'],[x['label'] for x in read(p/'stages.json')])
req,reply=read(p/'27.request.json'),read(p/'27.response.json')
key=reply['client_request_id']
stub=dict(client_request_id=key)
with tempfile.TemporaryDirectory() as tmp:
    f=Path(tmp)/index[key].name
    f.write_bytes(index[key].read_bytes())
    idx=catalog(f.parent)
    def expect(want,local=stub,wire=req):
        result=classify(idx,wire,local)
        assert result==want,(result,want)
        print(result)
    expect('pending_unknown')
    expect('reply_missing',reply)
    expect('no_record',dict(client_request_id='not-recorded'))
    expect('wire_mismatch',wire=dict(req,temperature=1))
    r=f.with_suffix('.response')
    r.write_bytes(index[key].with_suffix('.response').read_bytes())
    expect('server_only_model_reply')
    expect('reply_mismatch',dict(reply,choices=[]))
    for field in ('bridge_request_id','client_request_id'):
        r.write_text(json.dumps(dict(read(index[key].with_suffix('.response')),**{field:'wrong'})))
        expect('identity_unbound')
    (f.parent/'duplicate.wire').write_bytes(f.read_bytes())
    try:catalog(f.parent)
    except ValueError as e:assert str(e)=='ambiguous_client';print(e)
    else:raise AssertionError('duplicate accepted')
