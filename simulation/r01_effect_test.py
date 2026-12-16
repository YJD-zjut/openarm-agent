import json,hashlib
from pathlib import Path as P
from r01_effect import effect
def test():
    rows=[dict(step=i,time=i*.05,inside=True,free=True,basket=True,xyz=[0]*6,
               lift_mm=40,bilateral=True,unsupported=True,supported=True) for i in range(1,9)]
    def score(k='place',r=rows,after=0,**kw):
        return effect(k,r,after=after,**kw)['goal']
    assert score() and score('lift') and score('slide')
    assert score(after=3) is None
    assert score(r=rows[:5]+rows[6:]) is None
    assert score(r=rows[:-1]+[dict(rows[-1],free=False)]) is False
    assert score(r=rows[:-1]+[dict(rows[-1],xyz=[.01]*6)]) is False
    assert score('lift',rows[:-1]+[dict(rows[-1],bilateral=False)]) is False
    assert score('slide',[dict(rows[0],supported=False)]+rows[1:]) is False
    assert score(r=[dict(rows[0],inside=False)]+rows[1:]) is True
    assert score(report=None) and score(termination='budget')
    assert effect('place',rows,after=0,forbidden=True)['valid'] is False
    assert effect('place',rows,after=0)['valid'] is None
    assert score('observe',[dict(step=1,identity=True,frame=True,jaw_ok=True,contact_free=True)])
    assert score('observe',[dict(step=1,identity=True)]) is None
    gap=[rows[0],rows[2]]
    for kind,field in [('lift','bilateral'),('place','free')]:
        for value,expected in [(False,False),(None,None),(True,None)]:
            pair=[gap[0],dict(gap[1],**{field:value})]
            assert score(kind,pair) is expected
            assert score(kind,pair,after=3) is None
    assert score('lift',[gap[0],dict(gap[1],lift_mm=29)]) is False
def replay():
    for line in open('../../d41/paired.log'):
        if not line.startswith('MROW '):continue
        v=json.loads(line[5:]);p=P('runs')/v['run'];f=p/'evaluation/trace.jsonl'
        assert hashlib.sha256(f.read_bytes()).hexdigest()==v['trace_sha']
        t=list(map(json.loads,f.read_text().splitlines()))
        checks=json.loads(P('../../h43/release',v['key']+'.json').read_text())
        assert len(t)==len(checks)==v['steps']
        frames=[]
        for z in v['track']:
            i=z['step'];h=checks[i-1]
            assert h['i']==i and h['pred']==z['official']==t[i-1]['success']
            frames.append(dict(step=i,time=t[i-1]['state'][0],xyz=h['xyz'],inside=h['pred'],
                basket=any(n.startswith('basket_1_') for n in h['other']),
                free=not any('gripper' in n for n in h['other'])))
        e=json.loads((p/'events.json').read_text())
        c=next(x for x in reversed(e['calls']) if 'after' in x['result'])
        r=c['result']
        # Manually checked D041 terminal answers. No classifier used for new episodes.
        msg=json.loads((p/f"{len(e['requests'])-1}.native.json").read_text())['choices'][0]['message']
        claim='success' if msg['content'] else None
        assert bool(claim)==(e['termination']=='stop')
        assert frames[-1]['step']==r['after']['steps']==len(t)
        print(json.dumps(dict(key=v['key'],trace=v['trace_sha'],official=v['official'],
            strict=bool(v['actions'][-1].get('placed')),**effect('place',frames,
            after=r['before']['steps'],report=claim,control=r['status'],termination=e['termination']))))
if __name__=='__main__':
    test();replay()
