"""Open-ended per-goal effects. Report each withdrawal separately from the last state."""
from pathlib import Path
import json,sys,math
from rua_r05.placement_windows import partition,placement


def audit(root):
    ev=list(map(json.loads,next(root.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
    rows=list(map(json.loads,(root/'evaluation/a11.jsonl').read_bytes().splitlines()))
    tasks=[e for e in ev if e['kind'] in ('current_user_task','research_followup')]
    names={Path(f'rua_r05/protocol/R05S00{k}.txt').read_text().strip():v for k,v in [(5,19),(3,21)]}
    if len(tasks)!=2:raise ValueError('two actual task deliveries required')
    j=ev.index(tasks[1])
    segments=partition(rows,ev[:j],ev[j:])
    report=[]
    for window,task in zip(segments,tasks,strict=True):
        body=names[task['task']]
        obj=str(body)
        issues={e['execution']:e['cmd']['grip'] for e in ev if e['kind']=='dispatch' and 'grip' in e['cmd']}
        trials=[]
        for k,row in enumerate(window):
            if not row['terminal'] or issues.get(row['key'][0])!=-1:continue
            until=next((i for i in range(k+1,len(window)) if issues.get(window[i]['key'][0])==1),len(window))
            samples=window[k:until]
            last=samples[-1]
            trials.append(dict(released=row['key'][0],reclosed=until<len(window),
                before_next_close_or_end=last['key'][0],observed_s=last['time']-row['time'],
                terminal=last['terminal'],table_only_samples=sum(set(r['objects'][obj]['links'])=={1}
                and not any(b==body for _,b,_ in r['fingers']) for r in samples),samples=len(samples),
                measured_to_here=placement(window[:until],body)))
        report.append(dict(goal=task['id'],body=body,windows=trials,
            post_goal_drift_to_end_m=math.dist(window[-1]['objects'][obj]['xyz'],rows[-1]['objects'][obj]['xyz'])))
    return report

if __name__=='__main__':print(json.dumps(audit(Path(sys.argv[1])),indent=2))
