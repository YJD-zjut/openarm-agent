"""Offline diagnostic of a quarantined carry. Same samples, no actuation or receipt upgrade."""
import sys,json
from pathlib import Path
from rua_r06.quarantine import audit_tail,lines
from rua_r05.placement_windows import placement,verify_boxes
from r01_a11_guard import Track
from r03d_support import validate

def audit(p):
    e=lines(next(p.glob('?'*32+'.jsonl')))
    ops=lines(p/'control/audit.jsonl')
    q=audit_tail(e,ops)
    verify_boxes(p/'actual.xml','R08X')
    a=lines(p/'evaluation/a11.jsonl')
    key=q['unknown']
    j=next(i for i,r in enumerate(a) if r['key'][0]==key)
    left=a[next(i for i,r in enumerate(a) if r['terminal']):j]
    assert left[-1]['terminal'] and all(r['key'][0]==key for r in a[j:])
    row=left[-1]
    cmd=ops[-1]['cmd']
    assert set(cmd)=={'xyz','quat'}
    validate(dict(cmd,until_support=True),dict(eef=row['tcp']),row['facts'],1)
    def probe(flag):
        track=Track()
        prior=None
        for r in a:
            if r['key']!=prior:
                prior=r['key']
                loaded=track.facts['opposed_recent'] and r['action']!='release'
                if loaded and track.anchor is None:track.anchor=track.prev.copy()
                track.until_support=prior[0]==key and flag
            x=dict(r,objects={int(k):v for k,v in r['objects'].items()})
            err=track.update(x,r['action'],loaded)
            if prior[0]!=key:assert err is None and track.facts==r['facts']
            elif err or r['index']==q['worker_only']['first']['sample']:
                return dict(index=r['index'],error=err,landed=getattr(track,'landed',False))
        raise ValueError('missing first sample')
    ordinary,declared=probe(False),probe(True)
    assert ordinary['error']==q['worker_only']['first']['reason']=='support recontact'
    assert declared['index']==ordinary['index'] and declared['error'] is None and declared['landed']
    return dict(run=p.name,verified_dispatches=q['prefix_count'],prefix_only=placement(left,21),
        quarantine=q['worker_only'],ordinary=ordinary,declared=declared,
        limit='Track.update at first reported trigger only. Neither an execution nor a successful alternative.')
if __name__=='__main__':print(json.dumps(audit(Path(sys.argv[1])),indent=2,allow_nan=False))
