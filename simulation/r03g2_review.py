"""Offline G2 cross-checks. Uses evaluator archives only after episodes close."""
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
import json,tempfile
import numpy as np
from r03g_compare import rows,trace,events,root
from r01_a11_guard import Track,A1Scope,precheck
from r03d_support import tabletop

def stale(tag):
    rec=rows(tag)
    i=next(i for i,v in enumerate(rec) if v['error'])
    old=rec[i-1]
    v=rec[i]
    assert old['key']==v['key'] and old['facts']['supported'] and v['error']=='release support lost'
    scope=A1Scope.__new__(A1Scope)
    scope.key=v['key']
    scope.track=Track()
    scope.track.facts=old['facts'].copy()
    body,=[k for k,o in old['objects'].items() if 1 in o['links'] and not v['objects'][k]['links']]
    scope.track.body=int(body)
    scope.continuous=True
    scope.m=scope.parts=None
    scope.done=scope.loaded=False
    flags=[]
    scope.review=NS(action='release',flag=lambda i,e:flags.append(e))
    with tempfile.TemporaryDirectory() as td:
        scope.path=Path(td)/'control'
        for a in rec[i:]:
            scope.index=a['index']
            scope.terminal=a['terminal']
            scope.d=NS(time=a['time'],ctrl=np.array(a['ctrl']))
            scan=dict(a,objects={int(k):o for k,o in a['objects'].items()})
            with patch('r01_a11_guard.scan',return_value=([],scan)):
                scope.contacts(None,[])
            assert not any(scope.track.facts.values())
        first=scope.first_invalid_contact
        assert flags[0]==v['error']==first['reason'] and first['last_valid']==old['facts']
        for cmd in [dict(grip=-1),dict(grip=1),dict(xyz=[0,0,0])]:
            try:precheck(scope.track.facts,cmd)
            except ValueError:continue
            raise AssertionError('stale evidence authorized motion')
        return dict(first=first,subsequent_invalidated=len(rec)-i,old_terminal=rec[-1]['facts'])

def authority():
    result={}
    for tag in ('GS01','GS09','G2S02','G2S06','G2S19','G2S22'):
        contacts=rows(tag)
        origins={}
        offsets=[]
        table=[]
        for v in contacts:
            if v['action']!='carry':continue
            for k,o in v['objects'].items():
                if not any(b==int(k) for _,b,ok in v['fingers'] if ok):continue
                ref=origins.setdefault(k,np.array(o['rel']))
                offsets.append(float(np.linalg.norm(o['rel']-ref)))
                if o['links']==[1]:
                    table.append(tabletop(dict(v,objects={int(k):o}),int(k)))
        result[tag]=dict(max_relative_to_first_carry_m=max(offsets,default=None),n=len(offsets),table=sum(table),support=len(table))
    return result

def effects():
    a={}
    for tag,baseline,n in [('G2S13','G2S16',81),('G2S14','G2S16',93)]:
        x,y=rows(tag),rows(baseline)
        # Terminal samples duplicate a timestamp. Match by control time, not list index.
        pos=lambda v:np.array(v['objects']['19']['xyz'])
        def samples(r):return {v['time']:pos(v) for v in r if not v['terminal']}
        p,q=map(samples,(x,y))
        diff=[(t,float(np.linalg.norm(p[t]-q[t]))) for t in sorted(p.keys()&q.keys()) if not np.array_equal(p[t],q[t])]
        assert diff and diff[0][0]>=n*.05-1e-9
        a[tag]=dict(first_difference=diff[0],largest=max(diff,key=lambda i:i[1]))
    return a

def branches():
    assert trace('G2S10')==trace('G2S22')==trace('GS18')
    assert trace('G2S19')==trace('G2S06')==trace('GS06')
    controls=[v['ctrl'] for v in rows('G2S18') if v['terminal']]
    assert controls[1]==controls[2] and controls[1]!=controls[3]
    def path(tag):return [e['cmd'] for e in events(tag) if e['kind']=='dispatch']
    a,b=path('G2S25'),path('G2S26')
    assert a[-1]==b[-1] and len(a)==1 and len(b)==3 and trace('G2S25')[:10]==trace('G2S26')[:10]
    p=path('G2S24')
    assert len(p)==3 and np.linalg.norm(np.subtract(p[0]['xyz'],p[-1]['xyz']))>.5
    return dict(pulse_ctrl=controls,auto=a,segments=b,long=p)
if __name__=='__main__':
    if not __debug__:raise RuntimeError()
    report=dict(stale={t:stale(t) for t in ('GS01','GS09')},contact=authority(),effect=effects(),paths=branches())
    (root/'G2-review.json').write_text(json.dumps(report,indent=2,allow_nan=False))
    print(report['contact'],report['effect'])
