"""Read-only comparison of existing professional delegates on original S82 p1."""
import json,time
from pathlib import Path
from r03f_evidence import events
from r03g_ledger import audit
from r04_pose_read import packet
from r03c_options import options
from r03c_delegate import choose
from r04_route import candidates


def compare():
    root=Path(audit('R04S82',True)['run'])
    logs=events('R04S82');e=next(e for e in logs if e['kind']=='workspace_plan')
    plan=e['record'];obs=next(r for r in logs if r['kind']=='observation' and r['snapshot']==plan['snapshot'])
    source,data=packet(root,e,obs['steps']);goal=plan['prediction']['target']
    start=time.monotonic();paths=options(root/'actual.xml',data,goal)
    elapsed=time.monotonic()-start
    rot=list(candidates(root/'actual.xml',data,goal))
    return dict(source=source.name,target=goal,position_bends=paths,
                selected_position_bend=choose(data['eef'],goal['xyz'],paths),position_seconds=elapsed,
                rotation_bends=rot,scope='Original legal depth and body, no model, no integration. Future collision geometry and OSC path unknown.')

if __name__=='__main__':print(json.dumps(compare(),indent=2,allow_nan=False))
