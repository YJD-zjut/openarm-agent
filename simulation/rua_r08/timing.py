"""Offline R08 C/D. Join archived checked sensor paths with actual object motion."""
import json,sys
from pathlib import Path

def timeline(folder):
    def load(name):
        return json.loads((folder/(name+'.json')).read_bytes())
    h=load('history_audit')
    phys=load('physical')
    root=Path('runs')/h['run']
    events=[json.loads(s) for s in next(root.glob('?'*32+'.jsonl')).read_bytes().splitlines()]
    assert events[-1]==h['end'] and not h['end']['unknown']
    by={e['id']:e for e in events}
    calls={}
    for e in events:
        if e['kind']=='preflight':turn=e['turn']
        if e['kind']=='decision':
            cid=e['intent']['call_id']
            calls[e['id']]=(turn,cid,e['intent']['name'])
    # Only the controlled renderer's on/off envelope. No color classifier.
    changes=h['changes']
    start=None
    flashed={}
    for e in changes:
        if e['kind']=='renderer_change_after_sample':
            assert start is None
            start=e['step']
        elif e['kind']=='renderer_restore_after_sample':
            assert start is not None
            flashed.update({k:v for k,v in h['sources'].items() if start<int(k)<=e['step']})
            start=None
    assert start is None
    paths=('automatic','exact_history','gallery')
    first={k:min((t for v in flashed.values() for t in v[k]),default=None) for k in paths}
    lead=[r for r in load('latest_review')['rows'] if str(r.get('step')) in flashed]
    actions=[]
    for d in events:
        if d['kind']!='dispatch':continue
        key=d['execution']
        t,cid,name=calls[by[key]['decision']]
        o=phys['operations'][key]
        if o['action']=='reset':continue
        y0,y1=[round((o['object_'+k][1]-phys['start'][1])*1000,3) for k in ('start','end')]
        actions.append(dict(turn=t,tool=name,end_step=o['end'],object_y_before_mm=y0,
            object_y_after_mm=y1,observed_by_then=[k for k,v in first.items() if v is not None and v<=t],
            dispatch_y_m=d['cmd'].get('xyz',[None,None])[1],opposed_samples=o['opposed_samples']))
    assert len(actions)==len(phys['operations'])-1
    return dict(run=h['run'],flashed=flashed,first_wire=first,readiness=lead,actions=actions,
        scope='Direction from physics, availability from accepted requests. No inference of intent or causality.')
if __name__=='__main__':
    print(json.dumps(timeline(Path(sys.argv[1])),indent=2,allow_nan=False))
