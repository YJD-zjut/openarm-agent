"""Independent original records only. Separate transport claims from load evidence."""
import json, math
from hashlib import sha256
from .contrast14 import load, OUT

def inspect(n):
    data=load('R06S0'+str(n))
    ops,points,log=data['ops'],data['points'],data['log']
    raw=data['content']
    dispatch=[e for e in log if e['kind']=='dispatch']
    assert [e['execution'] for e in dispatch]==[o['receipt']['execution'] for o in ops[1:]]
    assert [e['cmd'] for e in dispatch]==[o['cmd'] for o in ops[1:]]
    last=ops[-1]['receipt']
    assert last['status']=='interrupted' and last['stop_confirmed'] is None and log[-1]['locked']
    fault=next(p for p in points if p['error'])
    assert fault['key'][0]==last['execution'] and fault['index']==last['first']['sample']
    contact=[]
    for op in ops:
        samples=[p for p in points if p['key'][0]==op['receipt']['execution']]
        assert len(samples)==25*op['receipt']['steps']+1
        if op['action']=='close':
            target=[p for p in samples if any(f[1]==19 for f in p['fingers'])]
            contact.append(dict(samples=len(samples),target=len(target),opposed=sum(
                {int(f[0]>=16) for f in p['fingers'] if f[1]==19 and f[2]}=={0,1} for p in target)))
    pre=[e for e in log if e['kind']=='preflight']
    turns=[];cost=0
    for i,e in enumerate(pre,1):
        base=data['run']+'/'+str(i)
        assert e['turn']==i and sha256(raw[base+'.wire']).hexdigest()==e['wire']
        assert sum(r['kind']=='delivery' and r['wire']==e['wire'] and r['accepted_response'] for r in log)==1
        reply=json.loads(raw[base+'.response'])
        cost+=reply['usage']['total_tokens']
        m=reply['choices'][0]['message']
        if i in ({3,16,24,46,76} if n==15 else {3,12,15,21}):
            turns.append(dict(turn=i,public=m.get('content'),tools=m.get('tool_calls')))
    pos=lambda p:p['objects']['19']['xyz']
    start=next(p for p in points if p['terminal'])
    held=[p for p in points if p['time']>=start['time']]
    side=json.loads(raw[data['run']+'/r06-opinion/1.response'])['usage']['total_tokens']
    return dict(run=data['run'],integrity=data['integrity'],turns=len(pre),main_tokens=cost,side_tokens=side,
        steps=ops[-1]['end'],dispatch=len(dispatch),close=contact,first=last['first'],finger_pairs=fault['fingers'],
        commands=[o['cmd'] for o in ops if o['action']=='move'],public_extracts=turns,
        max_target_rise_mm=max(pos(p)[2]-pos(start)[2] for p in held)*1000,
        max_target_travel_mm=max(math.dist(pos(p),pos(start)) for p in held)*1000,
        final_target_y_delta_mm=1000*(pos(held[-1])[1]-pos(start)[1]),
        final_hand_y_delta_mm=1000*(held[-1]['tcp'][1]-start['tcp'][1]),
        confirmed_stop=last['stop_confirmed'],locked=log[-1]['locked'])

if __name__=='__main__':
    result=[inspect(n) for n in (15,16)]
    (OUT/'result.json').write_text(json.dumps(result,indent=2,allow_nan=False))
    for x in result:print({k:v for k,v in x.items() if k not in ('commands','public_extracts','integrity')})
