"""Cross-check the model-facing clock, packet and action data after gs.py."""
from pathlib import Path
import gzip, json, sys
if not __debug__: raise RuntimeError('enable assertions')
root=Path('r03c_data')
def rows(p):return list(map(json.loads,p.read_bytes().splitlines()))
def get(p):return json.loads(p.read_bytes())
def diff(x,y):return [round((a-b)*1000,4) for a,b in zip(x,y,strict=True)]
for tag in sys.argv[1:]:
    d=root/tag
    events=rows(next(d.glob('?'*32+'.jsonl')))
    group=lambda k:[x for x in events if x['kind']==k]
    manifest=get(d/'files.json')
    trace=rows(d/'evaluation/trace.jsonl')
    assert trace[:81]==rows(root/'ES10/evaluation/trace.jsonl')
    clock=rows(d/'clock.jsonl')
    samples={}
    inputs={}
    last=0
    for u,s in zip(*[[r for r in clock if r['kind']==k] for k in ('input','sample')],strict=True):
        i=u['step']
        assert i==len(samples)+11==s['step'] and trace[i-1]['u']==u['u']
        assert last<u['ns']<s['ns']
        inputs[i]=u
        samples[i]=s
        last=s['ns']
    assert len(samples)==len(trace)-10
    raw=list(map(json.loads,gzip.open(d/'a11.jsonl.gz')))
    after=[x for x in raw if x['time']>=samples[81]['sim']-1e-9]
    xyz=lambda i:next(x['objects']['19']['xyz'] for x in after if abs(x['time']-samples[i]['sim'])<1e-9)
    held=[not x['objects']['19']['links'] and {g>=16 for g,k,ok in x['fingers'] if ok and k==19 and 14<=g<=17}=={True,False} for x in after]
    print(tag,'steps',len(trace),'air',sum(held),len(held),'object mm',diff(xyz(len(trace)),xyz(81)))
    total=0
    previous=None
    assert len(group('g_current'))==len(list(d.glob('*.response')))
    for i,e in enumerate(group('g_current'),1):
        t=e['step']
        p=e['packet']
        assert i==e['turn']==p['epoch'] and p==get(d/f'candidate-{i}.json')
        assert p['wire']==manifest[f'{i}.wire'] and p['response_sha']==manifest[f'{i}.response']
        assert p['send_ns']<p['response_ns']<=p['ready_ns']<=e['ns']
        assert samples[t]['ns']<=e['ns']
        response=get(d/f'{i}.response')
        total+=response['usage']['total_tokens']
        assert p['spent']==response['usage']['total_tokens']
        wire=get(d/f'{i}.wire.refs')
        msg=response['choices'][0]['message']
        if previous:
            cid,result=previous
            item,=[m for m in wire['messages'] if m.get('tool_call_id')==cid]
            assert json.loads(item['content'])==result
            if 'snapshot_id' in result:
                view=wire['messages'][wire['messages'].index(item)+1]['content']
                assert json.loads(view[0]['text'])['snapshot']['snapshot_id']==result['snapshot_id']
                assert sum(z['type']=='image_url' for z in view)==2
        else:
            body=json.loads(wire['messages'][2]['content'][0]['text'])
            j=round(body['time']/.05)
            assert body['eef']==samples[j]['eef']
            print('first sample',j,'send vs boundary ms',(p['send_ns']-samples[81]['ns'])/1e6)
        print(i,'delivered step',t,'inputs in flight',sum(p['send_ns']<x['ns']<p['response_ns'] for x in inputs.values()))
        if p['call'] is None:
            assert not msg.get('tool_calls') and msg['content']==group('answer')[0]['text'] and t==len(trace)
            break
        cid,name,a=p['call']
        call,=msg['tool_calls']
        assert [cid,name,a]==[call['id'],call['function']['name'],json.loads(call['function']['arguments'])]
        resolve,=[x for x in group('resolve_current') if x['turn']==i]
        outcome,=[x for x in group('outcome_current') if x['turn']==i]
        receipt,=[x['result'] for x in group('receipt') if x['call_id']==cid]
        previous=cid,receipt
        assert resolve['cid']==cid and resolve['actual']==samples[t]['eef'] and receipt['status']==outcome['status']
        print(name,receipt['status'])
        if name in ('shift_world','move'):
            previous=cid,dict(receipt,original_move=resolve['args'],resolved_frame='world point m, orientation xyzw')
            dispatch,=[x for x in group('dispatch') if x['execution']==receipt['execution']]
            assert e['ns']<=dispatch['wall_ns']<inputs[t+1]['ns']
            goal=dispatch['cmd']['xyz']
            if name=='shift_world':
                assert goal==[v+b for v,b in zip(resolve['actual'],a['delta_m'],strict=True)]
            else:assert goal==a['xyz_m']
            print('nominal TCP mm',diff(goal,resolve['actual']),'object mm',diff(xyz(outcome['step']),xyz(t)))
    assert i==len(group('g_current')) and len(group('answer'))==1
    print('tokens',total,'peak lag ms',max(r['ns']-r['due_ns'] for r in inputs.values())/1e6)
