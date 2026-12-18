"""Fixed comparison. Uses only the projected surface colour for selection."""
import json
import sys
import numpy as np
from general09 import Body
from evaluate import evaluate
from backend import put
from rua_e.tasks import task, grade, HOLDOUT


def fixed(case,goal):
    if case in HOLDOUT:
        raise ValueError('reserved')
    cfg,prompt,_,digest=task(case,goal)
    sim=Body(cfg)
    result=dict(prompt=prompt,config_sha=digest)
    print(case,goal,sim.run.name,flush=True)
    try:
        sim.get_robot_snapshot()
        options=[]
        for i,x in enumerate(sim.views['d415']):
            r,g,b=x['rgb']
            if (('绿色' in prompt and g>1.4*max(r,b)) or
                ('黄色' in prompt and min(r,g)>1.4*b and r>g) or
                ('蓝色' in prompt and b>1.4*max(g,r))):
                options.append(i)
        if len(options)!=1:
            raise ValueError('ambiguous_or_absent')
        snap=sim.snap
        try:
            sim.preview('invalid','d415',options[0])
        except ValueError as err:
            assert str(err)=='invalid_snapshot_or_loaded' and not sim.ops
            result['stale_rejected']=True
        else:
            raise AssertionError('stale preview')
        preview=sim.preview(snap,'d415',options[0],cfg.get('zone'))
        result['preview']=preview
        op=sim.dispatch('execute_grasp_attempt',preview_id=preview['options'][0]['preview_id'])
        if op['status']=='completed' and goal=='place':
            sim.get_robot_snapshot()
            sim.dispatch('place_on_support',x_m=cfg['zone'][0],y_m=cfg['zone'][1],
                         snapshot_id=sim.snap,after_operation=len(sim.ops))
    except ValueError as e:
        result['error']=str(e)
    finally:
        sim.close()
        put(sim.run/'fixed.json',result)
    report=evaluate(sim.run)
    summary=grade(case,goal,json.loads((sim.run/'config.json').read_text()),report)
    put(sim.run/'grade.json',summary)
    print(report['receipts'],summary['physical'],result.get('error'),flush=True)

if __name__=='__main__':
    for arg in sys.argv[1:]:
        fixed(*arg.split('-'))
