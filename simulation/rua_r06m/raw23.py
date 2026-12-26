"""Independent S023 review. Separate motion completion from sampled object response."""
from .contrast14 import load,OUT,SRC
from .event_chain import independent
from hashlib import sha256
from collections import Counter
from pathlib import Path
import io,json,base64
from PIL import Image

def review(tag):
    c=load('R06'+tag)
    log,ops,points=c['log'],c['ops'],c['points']
    root=c['run']
    def raw(name):return c['content'][root+'/'+name]
    def get(name):return json.loads(raw(name))
    def by(kind):return [r for r in log if r['kind']==kind]
    def sequence(i):return int(i['id'].split('/')[-1])
    assert [sequence(x) for x in log]==list(range(1,len(log)+1))
    pairing=independent(log,ops)
    assert not pairing['problems'],pairing
    assert [o['receipt']['execution'] for o in ops[1:]]==[r['execution'] for r in by('dispatch')]
    wires=[];responses={};usage=[];goals=[]
    for n,e in enumerate(by('preflight'),1):
        data=raw(f'{n}.wire')
        assert sha256(data).hexdigest()==e['wire'] and e['turn']==n
        wire=json.loads(data)
        wires.append(wire)
        for m in wire['messages']:
            content=m.get('content')
            if m['role']=='user' and isinstance(content,str) and content.startswith('Active goal (same ID'):
                row=json.JSONDecoder().raw_decode(content[content.index('{'):])[0]
                if not goals or goals[-1]['id']!=row['event_id']:
                    goals.append(dict(turn=n,id=row['event_id'],task=row['task']))
        if root+f'/{n}.response' not in c['content']:
            assert tag=='S021' and n==4 and e==log[-1]
            continue
        out=get(f'{n}.response')
        delivery,=[v for v in by('delivery') if v['wire']==e['wire']]
        assert delivery['accepted_response'] and delivery['wall_ns']>=e['wall_ns']
        usage.append(out['usage']['total_tokens'])
        for tool in out['choices'][0]['message'].get('tool_calls') or []:
            assert tool['id'] not in responses
            responses[tool['id']]=(n,tool['function'])
    rows=[]
    for op in ops:
        rec=op['receipt']
        key=rec['execution']
        pts=[p for p in points if p['key'][0]==key]
        assert len(pts)==rec['steps']*25+1 and pts[-1]['terminal']
        assert [v['index'] for v in pts[:-1]]==[[i,j] for i in range(1,rec['steps']+1) for j in range(1,26)]
        if key=='init':continue
        ex,=[r for r in by('execution') if r['id']==key]
        intent,=[r['intent'] for r in by('decision') if r['id']==ex['decision']]
        call=intent['call_id']
        n,fn=responses[call]
        reply,=[r['result'] for r in by('receipt') if r['call_id']==call]
        for body in (19,21):
            def obj(p):return p['objects'][str(body)]
            def sides(p):return {int(g>=16) for g,b,ok in p['fingers'] if b==body and ok}
            def table(p):
                val=1 in obj(p)['links']
                assert val==any(set(pair[2:4])=={1,body} for pair in p['pairs'])
                return val
            def xyz(p):return obj(p)['xyz']
            held=[p for p in pts if len(sides(p))==2 and not table(p)]
            rows.append(dict(body=body,cmd=op["cmd"],key=key,turn=n,tool=fn['name'],action=op['action'],status=rec['status'],
                      receipt_status=reply['status'],reported_load=reply.get('physical_feedback',{}).get('load_transfer'),
                      from_step=op['start'],to_step=op['end'],both_no_table=len(held),last_sides=len(sides(pts[-1])),
                      last_table=table(pts[-1]),first_xyz=xyz(pts[0]),last_xyz=xyz(pts[-1]),
                      peak_bilateral_free_z=max((xyz(p)[2] for p in held),default=None)))
    print(tag,len(log),len(wires),len(usage),sum(usage),len(by('decision')),len(by('dispatch')),flush=True)
    report=dict(run=root,integrity=c['integrity'],ledger=len(log),pairing=pairing,
            decisions=len(by('decision')),dispatches=len(by('dispatch')),goals=goals,
            preflights=len(wires),responses=len(usage),known_usage=sum(usage),rows=rows)
    seed=list(map(json.loads,c['content']['r06-memory/S023.jsonl'].splitlines()))
    reference=list(map(json.loads,(OUT.parent/'I01-R06HACCESS23/journal.jsonl').read_bytes().splitlines()))
    def without_key(record):return {k:v for k,v in record.items() if k!='key'}
    assert list(map(without_key,seed))==list(map(without_key,reference))
    turns=[]
    for n,w in enumerate(wires,1):
        names=[t['function']['name'] for t in w.get('tools',[])]
        msg=json.dumps(w['messages'])
        output=get(f'{n}.response')
        turns.append(dict(turn=n,offered='query_memory' in names,
            seed_visible=any(r['value']['content'] in msg or r['key'] in msg for r in seed),
            specific='release support lost' in msg,execution='/861' in msg,
            tools=[fn['name'] for i,fn in responses.values() if i==n],usage=output['usage']))
    end=ops[-1]['receipt']
    fault=next(p for p in points if p['key'][0]==end['execution'] and p['error'])
    assert fault['index']==end['first']['sample']
    assert log[-1]['unknown'] and log[-1]['locked'] and by('dispatch')[-1]['execution']==end['execution']
    r=next(x for x in rows if x['body']==19 and x['cmd'].get('release_continuity'))
    rest=[p for p in points if p['time']>=next(x['time'] for x in points if x['key'][0]==r['key'] and x['terminal'])]
    import math
    report.update(turns=turns,fault=fault,terminal=points[-1],seed_count=len(seed),
        box_table_no_pad_all=all(1 in p['objects']['19']['links'] and not any(b==19 for g,b,ok in p['fingers']) for p in rest),
        box_span=rest[-1]['time']-rest[0]['time'],box_max_drift=max(math.dist(p['objects']['19']['xyz'],rest[0]['objects']['19']['xyz']) for p in rest))
    print('missing specific', [v['turn'] for v in turns[48:] if not v['specific']],flush=True)
    print('offered',sum(t['offered'] for t in turns),'visible',sum(t['seed_visible'] for t in turns),'queries',sum(t['tools'].count('query_memory') for t in turns))
    (OUT/'result.json').write_text(json.dumps(report,indent=2))
review('S023')
