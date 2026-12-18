"""Exact clocks, autonomy and terminal observations. Cancellation is not feedback."""
import json,sys,gzip,math,hashlib
from r03f_evidence import events,root

def check(tag):
    d=root/tag
    e=events(tag)
    def one(k):return next(x for x in e if x['kind']==k)
    clock=list(map(json.loads,(d/'clock.jsonl').read_bytes().splitlines()))
    rows=list(map(json.loads,gzip.open(d/'a11.jsonl.gz')))
    assert (d/'evaluation/trace.jsonl').read_bytes().startswith((root/'ES10/evaluation/trace.jsonl').read_bytes())
    p=json.loads((d/'candidate-1.json').read_bytes())
    h=lambda f:hashlib.sha256((d/f).read_bytes()).hexdigest()
    assert h('1.response')==p['response_sha'] and p['wire']==json.loads((d/'files.json').read_bytes())['1.wire']
    t=p['captured']
    ns=lambda x:round((x-t)/1e6,3)
    published=next(x for x in clock if x['kind']=='publish')
    assert published['step']==75 and published['ns']>=t
    result=one('loaded_outcome')
    first=one('loaded_boundary')
    assert first['step']==81 and ((p['send_ns']<first['wall_ns'])==(tag=='FS13'))
    exp=any(x['kind']=='expired' for x in e)
    waits=[x for x in e if x['kind']=='receipt' and x['call_id'].startswith('wait')]
    assert all(r['result']['physical_feedback']['actual_steps']==12 for r in waits)
    post=[x for x in e if x['kind']=='dispatch' and x['wall_ns']>first['wall_ns'] and 'hold_steps' not in x['cmd']]
    if exp:assert result['status']=='cancelled' and not post
    end=rows[-1]
    assert end['terminal']
    data=dict(tag=tag,clock_ms_from_capture=dict(publish=ns(published['ns']),read=ns(p['received']),
        request=ns(p['send_ns']),response=ns(p['response_ns']),ready=ns(p['ready_ns']),
        boundary=ns(first['wall_ns']),outcome=ns(result['wall_ns'])),
        token=p['spent'],wait_steps=12*len(waits),call=p['call'],status=result['status'],step=result['step'],
        physical_writes=len(post),expired=exp,unknown=e[-1]['unknown'],end_facts=end['facts'],
        clearance_mm=1000*end['objects']['19']['clearance'],
        end_50ms_tcp_mm_s=math.dist(clock[-1]['eef'],clock[-3]['eef'])*20000)
    if post:
        data['next_input_ms']=ns(next(r['ns'] for r in clock if r['kind']=='input' and r['step']==82+12*len(waits)))
    return data
if __name__=='__main__':
    if not __debug__:raise RuntimeError('assertions required')
    for tag in sys.argv[1:]:print(json.dumps(check(tag),allow_nan=False))

def matched():
    ref=json.loads((root/'FS13/candidate-1.json').read_bytes())
    for tag in ('FS14','FS15'):
        d=root/tag
        p=json.loads((d/'matched.json').read_bytes())
        assert p['call']==ref['call'] and p['wire']==ref['wire']
        assert p['due_ns']-p['received']==ref['ready_ns']-ref['received']
        assert (root/'FS12/evaluation/trace.jsonl').read_bytes().startswith((d/'evaluation/trace.jsonl').read_bytes())
        e=events(tag)
        boundary,=[x for x in e if x['kind']=='loaded_boundary']
        outcome,=[x for x in e if x['kind']=='loaded_outcome']
        assert outcome['status']=='read' and (p['received']<boundary['wall_ns'])==(tag=='FS15')
        assert e[-1]['unknown'] is False and e[-1]['locked'] is False
        print(tag,'wait steps',outcome['step']-81,'response jitter ms',(p['ready_ns']-p['due_ns'])/1e6,
            'observe ms from capture',(outcome['wall_ns']-p['captured'])/1e6)
