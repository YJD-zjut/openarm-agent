"""Task-scoped physical facts for S010, without turning replies into success labels."""
import json,sys
from pathlib import Path
from rua_r06.reconcile import lines,check
from rua_r05.placement_windows import verify_boxes,partition,placement
from r01_a11_score import SIDE


def intervals(rows):
    spans=[];start=None;last=None
    for r in rows:
        obj=r['objects']['19']
        held=(not obj['links'] and obj['clearance']>.03 and
              {SIDE[a] for a,b,ok in r['fingers'] if b==19 and ok}=={0,1})
        if held and start is None:start=r['time']
        if not held and start is not None:
            spans.append(dict(start_s=start,end_s=last,duration_s=last-start));start=None
        last=r['time']
    if start is not None:spans.append(dict(start_s=start,end_s=last,duration_s=last-start))
    return spans


def audit(root):
    ev=lines(next(root.glob('?'*32+'.jsonl')))
    check(ev[-1]['kind']=='end','unfinished')
    verify_boxes(root/'actual.xml','R05W')
    tasks=[e for e in ev if e['kind'] in ('current_user_task','research_followup')]
    check(1<=len(tasks)<=2,'task count')
    expected=[Path(__file__).with_name(n).read_text().strip() for n in ('S010-task.txt','S010-followup.txt')]
    check([t['task'] for t in tasks]==expected[:len(tasks)],'task identity')
    raw=lines(root/'evaluation/a11.jsonl')
    split=ev.index(tasks[1]) if len(tasks)==2 else len(ev)
    parts=partition(raw,ev[:split],ev[split:])
    first=parts[0];spans=intervals(first)
    final=first[-1];obj=final['objects']['19']
    return dict(run=root.name,terminal=ev[-1],goals=[dict(id=t['id'],task=t['task']) for t in tasks],
        first=dict(observed_start_s=first[0]['time'],observed_end_s=final['time'],
                   free_opposed_over_30mm=spans,longest_observed_s=max((s['duration_s'] for s in spans),default=0),
                   last_clearance_m=obj['clearance'],last_support_links=obj['links'],
                   last_fingers=final['fingers']),
        followup=None if len(tasks)<2 else dict(physical=placement(parts[1],19),
            new_dispatches=sum(e['kind']=='dispatch' for e in ev[split:])),
        task_success=None,supervision=None,
        scope='Raw temporal physical measurements by actual goal boundary, including unverified samples if present. Terminal unknown is never cleared. Intervals are sampled contact+clearance, not force or full stability guarantees. No learned ability verdict.')


if __name__=='__main__':print(json.dumps(audit(Path(sys.argv[1])),indent=2,allow_nan=False))
