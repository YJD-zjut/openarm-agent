"""Developer intervention. Original S82 first goal, same initial scene, new trial."""
import sys
import numpy as np
from r03g_probe import control
from r03f_evidence import events
from r03g_ledger import audit
from r04_workspace import Workspace


def run(s,tag):
    assert tag in ('R04S91','R04S94')
    original=audit('R04S82',True)
    plan=next(e['record'] for e in events('R04S82') if e['kind']=='workspace_plan')
    from pathlib import Path
    with np.load(Path(original['run'])/'0.npz',allow_pickle=False) as old:
        for k in ('arm_q','eef','quat','jaw'):
            assert np.array_equal(s.arm.data[k],old[k]), k
    s.source='deterministic'
    s.event('controlled_original_goal',parent='R04S82',ref=plan['ref'],args=plan['args'])
    p=s.actor('preview','preview_move',plan['args'])
    assert p['status']=='read' and p['prediction']['target']==plan['prediction']['target']
    result=s.actor('route','follow_plan',dict(ref=p['ref'],route='auto' if tag=='R04S94' else 'rotation'))
    print('route',result['status'],result.get('output'),s.current()['steps'],flush=True)


if __name__=='__main__':
    control(sys.argv[1],run,Workspace,scene='R04B')
