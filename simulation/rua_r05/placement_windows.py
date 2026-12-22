"""Offline only. Reuse R04 placement metrics on measured R04F/G task windows."""
import json
from pathlib import Path
from hashlib import sha256
from r04b_tasks_score import motion
from rua_r05.task_evidence import window
from rua_r05.signal_history import check,one
from r01_a11_score import SIDE


def placement(rows, body):
    """Relabel only the two fields read by motion; preserve the raw scene."""
    check(body in (19,21),'unsupported binding')
    other=40-body
    def remap(b):
        return 19 if b==body else 21 if b==other else b
    bound=[dict(r,objects={'19':r['objects'][str(body)],'21':r['objects'][str(other)]},
                fingers=[[g,remap(b),ok] for g,b,ok in r['fingers']]) for r in rows]
    check(rows[0]['terminal'],'start must be measured')
    out=motion(bound)
    free=[r['objects']['19']['clearance'] for r in bound
          if not r['objects']['19']['links'] and r['objects']['19']['clearance']>0
          and {SIDE[g] for g,b,ok in r['fingers'] if b==19 and ok}=={0,1}]
    return dict(out,body=body,neighbor=other,start_s=rows[0]['time'],end_s=rows[-1]['time'],
        terminal_sample=rows[-1]['terminal'],max_free_clearance_m=max(free,default=None),
        object_contact_samples=sum(other in r['objects'][str(body)]['links'] for r in rows),
        last_links=rows[-1]['objects'][str(body)]['links'])


def retention(rows,body,initial_z):
    def held(r):
        item=r['objects'][str(body)]
        return (not item['links'] and item['clearance']>0 and
                {SIDE[g] for g,b,ok in r['fingers'] if b==body and ok}=={0,1})
    z=[r['objects'][str(body)]['xyz'][2] for r in rows]
    qualified=[held(r) and h-initial_z>.03 and h-z[0]>.03 for h,r in zip(z,rows)]
    start=qualified.index(True) if any(qualified) else None
    return dict(end_opposed_free=held(rows[-1]),end_z_change_from_initial=z[-1]-initial_z,
        end_z_change_from_task=z[-1]-z[0],first_above_both_s=None if start is None else rows[start]['time'],
        lost_samples_after_first=None if start is None else qualified[start:].count(False),
        observed_after_first_s=None if start is None else rows[-1]['time']-rows[start]['time'])


def verify_boxes(xml,scene):
    import mujoco
    import numpy as np
    from r03e_boxes import COLORS,layout
    cfg=layout(scene)
    model=mujoco.MjModel.from_xml_path(str(xml))
    for i,body in enumerate((19,21)):
        g=one(k for k in range(model.ngeom) if model.geom_bodyid[k]==body and model.geom_rgba[k,3]>0)
        check(model.geom_type[g]==mujoco.mjtGeom.mjGEOM_BOX and
              np.array_equal(model.geom_rgba[g],np.array(COLORS[cfg['objects'][i][3]].split(),dtype=np.float32))
              and np.array_equal(model.geom_size[g]*2,cfg['shapes09'][i][1]),'fixture binding')


def partition(rows,before,after):
    """A shared measured terminal is an anchor, never a new execution."""
    ids=[e['execution'] for e in before+after if e['kind']=='dispatch']
    check(len(ids)==len(set(ids)) and 'init' not in ids,'ambiguous dispatch')
    observed=[r['key'][0] for r in rows]
    from itertools import groupby
    check([k for k,_ in groupby(observed)]==['init']+ids,'unaccounted samples or missing execution')
    last=next((e['execution'] for e in reversed(before) if e['kind']=='dispatch'),'init')
    stop=len(rows)-1-observed[::-1].index(last)
    check(rows[stop]['terminal'],'missing completed sample boundary')
    first=next(i for i,r in enumerate(rows) if r['terminal'])
    return rows[first:stop+1],rows[stop:]


def evaluate(root):
    root=Path(root)
    ledger=one(root.glob('?'*32+'.jsonl'))
    data=root/'evaluation/a11.jsonl'
    events=list(map(json.loads,ledger.read_bytes().splitlines()))
    check(events[-1]['kind']=='end','unfinished')
    scene=one(e for e in events if e['kind']=='r05_config')['scene']
    check(scene in ('R04F','R04G'),'scene')
    verify_boxes(root/'actual.xml',scene)
    prompts=('R05S005.txt','R05S003.txt') if scene=='R04F' else ('R05S015.txt','R05S015-followup.txt')
    rows=list(map(json.loads,data.read_bytes().splitlines()))
    start=next(r for r in rows if r['terminal'])['time']
    initial=one(e for e in events if e['kind']=='current_user_task')
    tasks=[initial]+[e for e in events if e['kind']=='research_followup']
    check(len(tasks)<=2,'unexpected goals')
    parts=[window(rows,start,rows[-1]["time"])]
    boundary=None
    if len(tasks)==2:
        f=tasks[-1]
        before=events[:events.index(f)]
        states=[e['result']['body'] for e in before if e['kind']=='receipt'
                and (e['result'].get('body') or {}).get('id')==f['state_id']]
        times={b['time'] for b in states}
        times.update(e['state']['time'] for e in before if e['kind']=='sample'
                     and e['state']['id']==f['state_id'])
        parts=partition(rows,before,events[len(before):])
        boundary=dict(last_known_body_s=one(times),observed_end_s=parts[0][-1]['time'],
                      final_execution=parts[0][-1]['key'][0],
                      next_dispatch_count=sum(e['kind']=='dispatch' for e in events[len(before):]))
        check(boundary['last_known_body_s']<=boundary['observed_end_s'],'body clock beyond observations')
    outcomes=[]
    for i,t in enumerate(tasks):
        task=(Path(__file__).parent/'protocol'/prompts[i]).read_text().strip()
        check(t['task']==task,'unexpected requested task')
        part=parts[i]
        outcomes.append(dict(task_id=t['id'],task=task,physical=placement(part,(19,21)[i])))
        if i==1 and scene=='R04G':
            origin=next(r for r in rows if r['terminal'])
            outcomes[-1]['retention']=retention(part,21,origin['objects']['21']['xyz'][2])
    return dict(run=root.name,end=events[-1],boundary=boundary,windows=outcomes,learning_eligibility=None,
                task_success=None,hashes={str(p.relative_to(root)):sha256(p.read_bytes()).hexdigest()
                                         for p in (ledger,data)})
if __name__=='__main__':
    import sys
    print(json.dumps(evaluate(sys.argv[1]),indent=2,allow_nan=False))
