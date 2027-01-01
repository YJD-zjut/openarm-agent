"""Separate physical evidence per delivered goal. No online imports, task score or learned labels."""
import sys,json
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from rua_r05.exchanges import panda
from rua_r05.placement_windows import placement,partition,verify_boxes
from rua_r06.release_withdrawal import measure
from rua_r06.reconcile import lines
from r03e_boxes import layout

def extent(item,size):
    q=Rotation.from_quat(np.roll(item['quat'],-1)).as_matrix()
    radius=abs(q)@(np.asarray(size)/2.)
    return np.asarray(item['xyz'])+np.array([-radius,radius])

def relative(row,sizes):
    a,b=[extent(row['objects'][str(k)],s) for k,s in zip((19,21),sizes)]
    return dict(slot19_low_y_minus_slot21_high_y_m=float(a[0,1]-b[1,1]),
                x_overlap_signed_m=float(min(a[1,0],b[1,0])-max(a[0,0],b[0,0])),
                centers_m=[row['objects'][k]['xyz'] for k in ('19','21')])

def audit(root):
    ev=lines(next(root.glob('?'*32+'.jsonl')))
    assert ev[-1]['kind']=='end' and not ev[-1]['unknown']
    cfg,=[e for e in ev if e['kind']=='r05_config']
    key=cfg['scene']
    assert key in ('R08X','R08Y','R08Z')
    verify_boxes(root/'actual.xml',key)
    actual=layout(key)
    assert [v[3] for v in actual['objects']]==(['green','red'] if key=='R08X' else ['yellow','blue'])
    sizes=[v[1] for v in actual['shapes09']]
    panda(ev,lines(root/'control/audit.jsonl'))
    goals=[e for e in ev if e['kind'] in ('current_user_task','research_followup')]
    paths=[Path(__file__).with_name(f+'.txt') for f in ('cube','relative')]
    if key in ('R08Y','R08Z'):paths=[Path(__file__).parents[1]/'rua_r08m'/n for n in ('relocate.txt','next.txt')]
    if cfg['tag'] in ('R08SF063','R08SF068','R08SF071','R08SF094'):
        assert key=='R08Z'
        originals=paths
        paths=[Path(__file__).parents[1]/'rua_r08f'/('code_'+p.name) for p in originals]
        for expected,actual_path in zip(originals,paths):
            assert actual_path.read_text().endswith(expected.read_text())
    assert 1<=len(goals)<=2 and [g['task'] for g in goals]==[p.read_text().strip() for p in paths[:len(goals)]]
    split=ev.index(goals[1]) if len(goals)>1 else len(ev)
    parts=ev[:split],ev[split:]
    chunks=partition(lines(root/'evaluation/a11.jsonl'),*parts)
    windows=[]
    for g,b,events,rows in zip(goals,(21,19) if key=='R08X' else (19,21),parts,chunks):
        assert rows[0]['terminal'] and rows[-1]['terminal']
        action_ids=[e['execution'] for e in events if e['kind']=='dispatch']
        physical=placement(rows,b)
        for k in ('first_high_time_s','dy_since_high_m','tcp_withdrawal_m'):
            physical.pop(k) # legacy 30mm reference isn't this instruction
        windows.append(dict(goal=g['id'],body=b,dispatches=action_ids,measured=physical,
            start=relative(rows[0],sizes),end=relative(rows[-1],sizes),
            releases=measure(events,rows)['releases']))
    if len(windows)==2:assert windows[0]['end']==windows[1]['start']
    return dict(run=root.name,windows=windows,undelivered=2-len(goals),
        caveat='Projected box bounds. A positive Y gap proves axis separation, not nearness. Negative gap does not prove contact. No inferred goal success.')

if __name__=='__main__':print(json.dumps(audit(Path(sys.argv[1])),indent=2,allow_nan=False))
