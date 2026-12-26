"""Known task-scoped physical stages before an isolated unknown suffix.

A retreat followed by another approach must not be reported as 'no retreat'.
Never substitutes an intermediate stage for the original final task result.
"""
import json
from pathlib import Path
import sys
from rua_r06.attempts import audit as attempts
from rua_r06.quarantine import audit_tail
from rua_r06.reconcile import lines
from rua_r06.release_withdrawal import measure
from rua_r05.placement_windows import partition


def audit(root):
    ev=lines(next(root.glob('?'*32+'.jsonl')));ops=lines(root/'control/audit.jsonl')
    prefix=audit_tail(ev,ops);raw=lines(root/'evaluation/a11.jsonl');bound=attempts(root)
    goals=[e for e in ev if e['kind'] in ('current_user_task','research_followup')]
    split=ev.index(goals[1]) if len(goals)==2 else len(ev)
    windows=partition(raw,ev[:split],ev[split:]);cycles=[]
    for i,goal in enumerate(goals):
        selected=[a for a in bound['attempts'] if a['goal']==goal['id']]
        closing=[a['execution'] for a in selected];rows=windows[i]
        for n,a in enumerate(selected):
            start=next(j for j,x in enumerate(rows) if x['key'][0]==a['execution'])
            stop=next((j for j,x in enumerate(rows) if x['key'][0] in closing[n+1:]),len(rows))
            span=rows[start:stop]
            cut=next((j for j,x in enumerate(span) if x['key'][0]==prefix['unknown']),len(span))
            span=span[:cut]
            if span:
                cycles.append(dict(goal=goal['id'],body=a['body'],close=a['execution'],
                                   withdrawal=measure(ev,span)))
    return dict(run=root.name,prefix_audit=prefix,cycles=cycles,
        scope='Known physical prefix only, task-specific closing windows. Maximum TCP distance may precede approach for a later regrasp; not final task success. Original unknown and whole-window scores unchanged.')


if __name__=='__main__':print(json.dumps(audit(Path(sys.argv[1])),indent=2,allow_nan=False))
