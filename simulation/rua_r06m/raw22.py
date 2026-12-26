"""Independent S021/22 review. Separate motion completion from sampled object response."""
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
    part=json.loads((SRC/('76ad24cc_'+tag+'.json')).read_bytes())
    assert part['run']==root and log[-16:]==part['ledger_tail']
    assert all(all(op[k]==v for k,v in sub.items()) for op,sub in zip(ops[-len(part['audit_tail']):],part['audit_tail'],strict=True))
    manifest={name:h for h,name in (x.split(None,1) for x in (SRC/('R06'+tag)/'originals.sha256').read_text().splitlines())}
    for file,meta in part['source_files'].items():
        assert manifest[file[5:]]==meta['sha256']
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
        def obj(p):return p['objects']['19']
        def sides(p):return {int(g>=16) for g,b,ok in p['fingers'] if b==19 and ok}
        def table(p):
            val=1 in obj(p)['links']
            assert val==any(set(pair[2:4])=={1,19} for pair in p['pairs'])
            return val
        def xyz(p):return obj(p)['xyz']
        held=[p for p in pts if len(sides(p))==2 and not table(p)]
        rows.append(dict(key=key,turn=n,tool=fn['name'],action=op['action'],status=rec['status'],
                  receipt_status=reply['status'],reported_load=reply.get('physical_feedback',{}).get('load_transfer'),
                  from_step=op['start'],to_step=op['end'],both_no_table=len(held),last_sides=len(sides(pts[-1])),
                  last_table=table(pts[-1]),first_xyz=xyz(pts[0]),last_xyz=xyz(pts[-1]),
                  peak_bilateral_free_z=max((xyz(p)[2] for p in held),default=None)))
    print(tag,len(log),len(wires),len(usage),sum(usage),len(by('decision')),len(by('dispatch')),flush=True)
    report=dict(run=root,integrity=c['integrity'],ledger=len(log),pairing=pairing,
            decisions=len(by('decision')),dispatches=len(by('dispatch')),goals=goals,
            preflights=len(wires),responses=len(usage),known_usage=sum(usage),rows=rows)
    if tag=='S022':
        compact=json.loads((SRC/'a9b719d9.json').read_bytes())
        for file,meta in compact['source_files'].items():
            assert sha256(c['content'][file[5:]]).hexdigest()==meta['sha256']
        end=ops[-1]['receipt']
        fault=next(p for p in points if p['key'][0]==end['execution'] and p['error'])
        assert fault['index']==end['first']['sample']
        assert not any(v['execution']==end['execution'] for v in by('effect'))
        assert log[-1]['unknown'] and log[-1]['locked']
        assert by('dispatch')[-1]['execution']==end['execution']
        for row in compact['failure_window']:
            actual,=[p for p in points if p['key'][0]==end['execution'] and p['index']==row['index']]
            missing=set(row)-set(actual)
            if missing:
                assert missing=={"contact_invalid_since"} and row["index"]==[6,14] and row["contact_invalid_since"] is None
                report["compact_only_null_at_6_14"]=sorted(missing)
            assert all(actual[k]==v for k,v in row.items() if k not in missing)
        last=wires[-1]['messages']
        assert get('40.response')['choices'][0]['message']['content']==by('answer')[-1]['text']
        sensor=next(r for r in log if sequence(r)==632)
        src=sensor['result']['source']
        assert src['evidence']=='sha256:'+manifest[root+'/r05-frame-130.npz']
        assert json.loads(last[-3]['content'])==sensor['result']
        assert json.loads(last[-2]['content'])==next(r for r in log if sequence(r)==635)['result']
        pictures=[]
        for item in last[-1]['content']:
            if item['type']=='image_url':
                blob=base64.b64decode(item['image_url']['url'].split(',',1)[1],validate=True)
                im=Image.open(io.BytesIO(blob));im.load()
                pictures.append(dict(sha256=sha256(blob).hexdigest(),size=im.size))
        assert len(pictures)==2 and 'Historical only' in last[-1]['content'][0]['text']
        earlier=next(p for p in points if p['terminal'])
        verified=[p for p in points if p['key'][0]!=end['execution']]
        high=next(p for p in verified if len(sides(p))==2 and not table(p) and xyz(p)[2]>xyz(earlier)[2]+.03)
        report.update(lift_mm=max(xyz(p)[2]-xyz(earlier)[2] for p in verified if len(sides(p))==2 and not table(p))*1000,
           negative_y_from_30mm_mm=1000*(xyz(high)[1]-xyz(verified[-1])[1]),
           first_fault=fault['index'],pictures=pictures,latest_image_time=src['sim_s'],
           post_unknown_tools=[f['name'] for n,f in responses.values() if n>rows[-1]['turn']],
           frame130_original_in_subset=root+'/r05-frame-130.npz' in c['content'])
    return report

for tag in ['S021','S022']:
    result=review(tag)
    (OUT/(tag+'.json')).write_text(json.dumps(result,indent=2,allow_nan=False))
