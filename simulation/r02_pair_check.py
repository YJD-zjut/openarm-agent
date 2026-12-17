"""Score measured body packets at both boundaries independently of text."""
from pathlib import Path
import json,math,sys,hashlib
import numpy as np
from r02_core_trial_audit import audit_turn

def score(run):
    ledger,=run.glob('?'*32+'.jsonl')
    events=list(map(json.loads,ledger.read_bytes().splitlines()))
    p,=[e for e in events if e['kind']=='pair']
    cuts=[i for i,e in enumerate(events) if e['kind']=='research_followup' or
          (e['kind']=='stage' and e['index']==1)]
    assert len(cuts)<=1
    cut=cuts[0] if cuts else len(events)
    closed=events[-1]
    incomplete=closed['kind']=='preflight'
    if incomplete:
        assert not (run/f"{closed['turn']}.response").exists()
    else:
        assert closed['kind']=='end' and not closed['unknown']
    end=next((e for e in events if e['kind']=='pair_end'),None)
    audit=list(map(json.loads,(run/'control/audit.jsonl').read_bytes().splitlines()))
    trace=(run/'evaluation/trace.jsonl').read_bytes()
    assert len(trace.splitlines())==audit[-1]['end']
    if end: assert end['state']['steps']==audit[-1]['end']
    assert all(a['receipt']['status']=='segment_finished' and not a['receipt']['first'] for a in audit[:-1])
    assert audit[-1]['receipt']['status']==('segment_finished' if end or incomplete else 'interrupted')
    result=[]
    step=10
    for goal,group in zip(p['goals'],(events[:cut],events[cut:])):
        if not group: break
        actions=[e['intent'] for e in group if e['kind']=='decision']
        effects=[e['result'] for e in group if e['kind']=='effect']
        if effects: step=effects[-1]['steps']
        packets=[]
        for f in run.glob('*.npz'):
            with np.load(f) as data:
                if int(data['steps'])==step:
                    packets.append([*data['eef'],*data['quat']])
        assert packets and np.allclose(packets,packets[0])
        pos,quat=packets[0][:3],packets[0][3:]
        mm=1000*math.dist(goal,pos)
        rad=2*math.acos(min(1,abs(quat[0])/math.hypot(*quat)))
        result.append(dict(mm=mm,rad=rad,met=mm<=2 and rad<=.045,steps=step,
                          actions=actions,effects=effects))
    turns=[]
    for offer in (r for r in events if r['kind']=='core_offer'):
        t=offer['turn']
        if incomplete and t==closed['turn']: continue
        row=audit_turn((run/f'{t}.wire').read_bytes(),(run/f'{t}.response').read_bytes(),events,turn=t,offer=offer)
        assert row['accepted_response'] and bool(offer['offered'])==(p['comparison'] in ('E1','E3'))
        turns.append(row)
    return dict(run=run.name,protocol=p,stages=result,turns=turns,
                total=sum(t['usage']['total_tokens'] for t in turns),
                active_s=None if incomplete else ((end or events[-2])['wall_ns']-p['wall_ns'])/1e9,
                missing_response=closed['turn'] if incomplete else None,
                followup=bool(cuts),terminal=audit[-1]['receipt'],
                trace=hashlib.sha256(trace).hexdigest())

if __name__=='__main__':
    print(json.dumps([score(Path(f)) for f in sys.argv[1:]],indent=2))
