"""Archived decision revision versus actual transport. No policy or dynamics."""
import json
from math import dist
from .contrast14 import load, OUT
from .delivery16 import inspect


def audit(n=17):
    data=load('R06S0'+str(n))
    turns=inspect(n)
    raw=data['content']
    def item(n,kind):
        return json.loads(raw[data['run']+'/'+str(n)+'.'+kind])
    def reply(n):
        return item(n,'response')['choices'][0]['message']
    notes=[]
    for turn in ((3,12) if n==17 else (5,)):
        call,=reply(turn)['tool_calls']
        assert call['function']['name']=='save_asset'
        args=json.loads(call['function']['arguments'])
        assert args['key']=='transport'
        echo,=[m for m in item(turn+1,'wire')['messages'] if m.get('tool_call_id')==call['id']]
        notes.append(dict(turn=turn,value=args['value'],receipt=json.loads(echo['content'])))
    if n==17:
        assert turns[10]['tools']==['observe']
        assert any('negative Y' in str(m['content']) and str(m['content']).startswith('Automatic') for m in item(11,'wire')['messages'])
        fresh=turns[11]['snapshots'][-1]
        assert fresh['image_refs'] and fresh['snapshot'] not in [s['snapshot'] for s in turns[10]['snapshots']]
    else:
        fresh=turns[12]['snapshots'][-1]
        for turn in (13,19,23):
            text=reply(turn)['content'].lower()
            assert 'green' in text and 'blue' in text
    log=data['log']
    assert log[-1]['kind']=='end' and not log[-1]['locked'] and not log[-1]['unknown']
    ops=data['ops']
    dispatch=[r for r in log if r['kind']=='dispatch']
    assert [r['execution'] for r in dispatch]==[o['receipt']['execution'] for o in ops[1:]]
    assert [r['cmd'] for r in dispatch]==[o['cmd'] for o in ops[1:]]
    points=data['points']
    for o in ops:
        samples=[p for p in points if p['key'][0]==o['receipt']['execution']]
        assert len(samples)==25*o['receipt']['steps']+1 and samples[-1]['terminal']
        assert o['receipt']['status']=='segment_finished'
        assert not any(p['error'] for p in samples)
    start=next(p for p in points if p['terminal'])
    a=points[points.index(start):]
    def pos(p):return p['objects']['19']['xyz']
    def held(p):
        return not p['objects']['19']['links'] and {int(g>=16) for g,b,ok in p['fingers'] if b==19 and ok}=={0,1}
    high=next(p for p in a if held(p) and pos(p)[2]-pos(start)[2]>.03)
    opened,=[p for p in a if p['action']=='release' and p['terminal']]
    tail=a[a.index(opened):]
    assert all(1 in p['objects']['19']['links'] and not p['fingers'] for p in tail)
    settled=[]
    for p in reversed(a):
        if not (1 in p['objects']['19']['links'] and not p['fingers']):break
        settled.append(p)
    def dy(p):return (pos(a[-1])[1]-pos(p)[1])*1000
    import base64, io
    import numpy as np
    from PIL import Image
    def frame(key):
        wire=json.loads(raw[data['run']+'/'+key+'.wire'])
        panels=[m['content'] for m in wire['messages'] if isinstance(m['content'],list)]
        uri=next(q['image_url']['url'] for q in panels[-1] if q['type']=='image_url')
        return np.array(Image.open(io.BytesIO(base64.b64decode(uri.split(',')[1]))).convert('RGB'),dtype=int)
    initial,side,current=map(frame,['1','r06-opinion/1',('12' if n==17 else '13')])
    def blue(x):return (x[:,:,2]>x[:,:,0]) & (x[:,:,2]>x[:,:,1])
    mask=blue(initial)&blue(side)&(blue(current[:,:,::-1]) if n==17 else blue(current))
    y,x=np.nonzero(mask)
    pixels=dict(count=len(x),bbox=[int(x.min()),int(y.min()),int(x.max()),int(y.max())],
                rgb_medians=[np.median(img[mask],axis=0).tolist() for img in [initial,side,current]])
    assert [r['receipt']['saved']['revision'] for r in notes]==([1,2] if n==17 else [1])
    assert all(r['receipt']['saved']['value']==r['value'] for r in notes)
    return dict(pixel_change=pixels,drift_from_end_mm=1000*max(dist(pos(p),pos(a[-1])) for p in settled),run=data['run'],source=data['integrity'],main=len(turns),
        cost=sum(item(i,'response')['usage']['total_tokens'] for i in range(1,len(turns)+1)),
        side=json.loads(raw[data['run']+'/r06-opinion/1.response'])['usage']['total_tokens'],
        notes=notes,observation=fresh,commands=[o['cmd'] for o in ops[1:]],steps=ops[-1]['end'],
        lift_mm=1000*max(pos(p)[2]-pos(start)[2] for p in a if held(p)),
        net_y_mm=dy(start),after30_y_mm=dy(high),
        table_tail_s=a[-1]['time']-settled[-1]['time'],
        drift_mm=1000*max(dist(pos(p),pos(settled[-1])) for p in settled),
        after_release_s=a[-1]['time']-opened['time'],
        withdrawal_from_release_mm=1000*dist(opened['tcp'],a[-1]['tcp']),
        withdrawal_from_contact_window_mm=1000*dist(settled[-1]['tcp'],a[-1]['tcp']),
        neighbor_max_mm=1000*max(dist(p['objects']['21']['xyz'],start['objects']['21']['xyz']) for p in a),
        public_updates=[reply(t)['content'] for t in ([13,19,23] if n==18 else [12])],final=reply(len(turns))['content'])


if __name__=='__main__':
    import sys
    result=audit(int(sys.argv[1]) if len(sys.argv)>1 else 17)
    (OUT/'result.json').write_text(json.dumps(result,indent=2))
    print({k:v for k,v in result.items() if isinstance(v,(float,int))})
