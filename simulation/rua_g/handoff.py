"""Run alongside gs.py. Original responses checked by tool, no model or integration."""
from pathlib import Path
import json,gzip,math,sys
if not __debug__:raise RuntimeError('enable assertions')
root=Path('r03c_data')
rows=lambda p:list(map(json.loads,p.read_bytes().splitlines()))
read=lambda p:json.loads(p.read_bytes())
delta=lambda x,y:[round((a-b)*1000,4) for a,b in zip(x,y,strict=True)]
for tag in sys.argv[1:]:
    d=root/tag
    log=rows(next(d.glob('?'*32+'.jsonl')))
    def one(k):
        x,=[e for e in log if e['kind']==k]
        return x
    ctrl=rows(d/'control/audit.jsonl')
    trace=rows(d/'evaluation/trace.jsonl')
    if tag in ('GS07','GS08','GS18','GS19'):
        check=one('payload_check')
        r=check['report']
        later=[e for e in log[log.index(check)+1:] if e['kind']=='dispatch']
        assert trace[:100]==rows(root/'GS06/evaluation/trace.jsonl')[:100]
        print(tag,'observed excluded clear dispatch',r['observed'],r['excluded'],r['clear'],len(later),
              'start hits',r['rows'][0]['link_hits'],'min gap mm',min(x['table_gap_m'] for x in r['rows'])*1000)
        if not r['clear']:assert not later
        continue
    if tag=='GS10':
        assert [x['cmd'].get('hold_steps') for x in ctrl[3:6]]==[54,54,12]
        for x in ctrl[1:]:
            print(tag,x['end'],math.dist(x['cmd']['xyz'],x['end46']['eef'])*1000,'mm')
        continue
    if not any(e['kind']=='g_boundary' for e in log):continue
    boundary,delivery,out=[one(k) for k in ('g_boundary','g_delivery','g_outcome')]
    assert trace[:81]==rows(root/'ES10/evaluation/trace.jsonl')
    assert boundary['step']==81 and out['step']==len(trace)
    t=delivery['step']
    c=delivery['candidate']
    tick=rows(d/'clock.jsonl')
    steps={}
    prev=0
    for u,s in zip(*[[x for x in tick if x['kind']==k] for k in ('input','sample')],strict=True):
        i=u['step']
        assert i==len(steps)+11==s['step'] and trace[i-1]['u']==u['u']
        assert prev<u['ns']<s['ns']
        prev=s['ns']
        steps[i]=(u,s)
    assert len(steps)==len(trace)-10
    sample=lambda j:steps[j][1]
    if 'parent' not in c:
        files=read(d/'files.json')
        assert read(d/'candidate-1.json')==c and files['1.wire']==c['wire'] and files['1.response']==c['response_sha']
        wire=read(d/'1.wire.refs')
        body=json.loads(wire['messages'][2]['content'][0]['text'])
        j=round(body['time']/.05)
        assert body['eef']==sample(j)['eef']
        times=[c[k] for k in ('captured','received','send_ns','response_ns','ready_ns')]+[delivery['ns']]
        assert times==sorted(times)
        response=read(d/'1.response')
        calls=response['choices'][0]['message'].get('tool_calls',[])
        assert (c['call'] is None and not calls) or (len(calls)==1 and c['call']==[calls[0]['id'],calls[0]['function']['name'],json.loads(calls[0]['function']['arguments'])])
        print(tag,'frame',j,'token',response['usage']['total_tokens'],'cached',response['usage']['prompt_tokens_details']['cached_tokens'],
              'send vs last sample ms',(c['send_ns']-sample(81)['ns'])/1e6,'prefix inputs during inference',
              [i for i,(u,s) in steps.items() if i<=81 and c['send_ns']<=u['ns']<=c['response_ns']],
              'ready to delivery ms',(delivery['ns']-c['ready_ns'])/1e6)
    else:
        assert c['parent']=='GS11' and c['call']==read(root/'GS11/candidate-1.json')['call']
    used=[e for e in log if e['kind']=='consume_candidate']
    post=[e for e in log[log.index(delivery)+1:] if e['kind']=='dispatch']
    if c['epoch']!=delivery['epoch']:
        assert not used and not post and t==len(trace) and out['result']=='cancelled'
    elif c['call'] and c['call'][1]=='move':
        event,=post
        assert len(used)==1 and used[0]['cid']==c['call'][0]
        assert delivery['ns']<=used[0]['wall_ns']<=event['wall_ns']<=steps[t+1][0]['ns']
        goal=event['cmd']['xyz']
        assert goal==c['call'][2]['xyz_m']
        print(tag,'target minus TCP mm at frame75/boundary81/delivery',*[delta(goal,sample(k)['eef']) for k in (75,81,t)],
              'first TCP change mm',delta(sample(t+1)['eef'],sample(t)['eef']))
    raw=list(map(json.loads,gzip.open(d/'a11.jsonl.gz')))
    after=[x for x in raw if x['time']>=sample(81)['sim']-1e-9]
    assert all(not x['objects']['19']['links'] and {g>=16 for g,k,ok in x['fingers'] if ok and k==19 and 14<=g<=17}=={True,False} for x in after)
    print(tag,t,len(trace),out['result'],'object delta mm',delta(after[-1]['objects']['19']['xyz'],after[0]['objects']['19']['xyz']))
