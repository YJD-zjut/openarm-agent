"""Audit target-specific evidence, keep raw unconfirmed tail out of transport scoring."""
from .contrast14 import OUT,load
from .delivery16 import inspect
from math import dist
import json


def review(data):
    ops=data['ops'];log=data['log'];a=data['points']
    ids=[o['receipt']['execution'] for o in ops]
    assert ids[1:]==[e['execution'] for e in log if e['kind']=='dispatch']
    assert all(o['receipt']['status']=='segment_finished' for o in ops[:-1])
    last=ops[-1]['receipt']
    assert log[-1]['locked'] and log[-1]['unknown'] and last['status']=='unknown'
    assert last['stop_confirmed'] is None
    assert not any(e['kind']=='effect' and e['execution']==ids[-1] for e in log)
    before=[p for p in a if p['key'][0]!=ids[-1]]
    tail=a[len(before):]
    assert before[-1]['terminal'] and len(tail)==last['steps']*25+1
    assert all(p['key'][0]==ids[-1] for p in tail)
    def ob(p):return p['objects']['21']
    def sides(p):return {int(g>=16) for g,b,ok in p['fingers'] if b==21 and ok}
    def table(p):
        t=1 in ob(p)['links']
        assert t==any(set(pair[2:4])=={1,21} for pair in p['pairs'])
        return t
    def xyz(p):return ob(p)['xyz']
    start=next(p for p in before if p['terminal'])
    held=[p for p in before if not ob(p)['links'] and len(sides(p))==2]
    high=next(p for p in held if xyz(p)[2]-xyz(start)[2]>.03)
    fault=next(i for i,p in enumerate(tail) if p['error'])
    bad=tail[fault]
    assert bad['index']==last['first']['sample']
    assert not table(bad) and len(sides(bad))<2
    assert all(table(p) or len(sides(p))==2 for p in tail[:fault])
    later=next((p for p in tail[fault+1:] if table(p)),None)
    return dict(run=data['run'],integrity=data['integrity'],known_steps=ops[-2]['end'],confirmed=len(ops)-2,
       command=ops[-1]['cmd'],end=last,first_gap_mm=1000*ob(bad)['clearance'],
       fingers=bad['fingers'],prior_off_table_bilateral=sum(not table(p) for p in tail[:fault]),
       later_raw_table_time=later['time'] if later else None,
       max_unconfirmed_target_travel_mm=1000*max(dist(xyz(p),xyz(before[-1])) for p in tail),
       known_lift_mm=1000*max(xyz(p)[2]-xyz(start)[2] for p in held),
       y_after_rise_mm=1000*(xyz(before[-1])[1]-xyz(high)[1]),
       net_y_mm=1000*(xyz(before[-1])[1]-xyz(start)[1]))


def main():
    s=load('R06S020')
    turns=inspect(20)
    def item(i,suffix):
        return json.loads(s['content'][s['run']+'/'+str(i)+'.'+suffix])
    goals={item(i,'wire')['messages'][1]['content'] for i in range(1,len(turns)+1)}
    assert len(goals)==1 and 'blue cube' in next(iter(goals))
    assert not any(e['kind']=='research_followup' for e in s['log'])
    public=item(16,'response')['choices'][0]['message']['tool_calls'][0]
    assert json.loads(public['function']['arguments'])==dict(command='open',drive_steps=12,release_continuity='hand_or_table')
    report=dict(turns=len(turns),main_tokens=sum(item(i,'response')['usage']['total_tokens'] for i in range(1,len(turns)+1)),
                goal=next(iter(goals)),cases={'S020':review(s)})
    for tag in ('D009','D010'):
        d=load('R06'+tag)
        assert [o['cmd'] for o in d['ops'][:-1]]==[o['cmd'] for o in s['ops'][:-1]]
        def prefix(case):
            return [{k:v for k,v in row.items() if k!='key'} for row in case['points']
                    if row['key'][0]!=case['ops'][-1]['receipt']['execution']]
        assert prefix(s)==prefix(d)
        report['cases'][tag]=review(d)
    (OUT/'result.json').write_text(json.dumps(report,indent=2))
    print(report['turns'],report['main_tokens'],[(tag,r['first_gap_mm'],r['prior_off_table_bilateral']) for tag,r in report['cases'].items()])

if __name__=='__main__':main()
