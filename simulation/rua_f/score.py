"""Offline only, v1: report strict legacy outcome alongside observable effects."""
import json
from pathlib import Path
import numpy as np
from evaluate import evaluate
from rua_f.evidence import assessment
from rua_e.tasks import grade


def relation(*, released, table_only, position_ok, interrupted):
    if interrupted or None in (released,table_only,position_ok):
        return None
    return bool(released and table_only and position_ok)


def score(path):
    p=Path(path)
    read=lambda n:json.loads((p/(n+'.json')).read_text())
    cfg=read('config')
    case,goal=cfg['case'].split('-')
    report=evaluate(p)
    g=grade(case,goal,cfg,report)
    o=g['target']
    ops=read('operations')
    auto=(p/'events.json').exists()
    e=read('events') if auto else {}
    stages=read('stages')
    stopped=any(x.get('halted') for x in ops) or (p/'collision.json').exists()
    actions={x['tool'] for x in ops}
    agency='developer' if not auto else ('selected' if actions & {'execute_grasp_attempt','place_on_support'} else ('free' if actions else 'unknown'))
    # Follow time advances after the last decision. Never use it as feedback.
    w=read('window') if (p/'window.json').exists() else None
    interrupted=stopped or (w is not None and w['interrupted'] is not None)
    lifted=o['hold_samples_max']>=100
    released=lifted and any(x['label']=='release' and 'finished_time' in x for x in stages)
    zone=None if goal!='place' else o['zone_error_m']<=.015
    resting=relation(released=released,table_only=o['stable_support'],
                     position_ok=zone,interrupted=interrupted)
    result=assessment(trial=p.name,actual=dict(target=o,wrong_lift=g['wrong_lift'],
        other_excursion_m=g['other']['excursion_m'],lifted=lifted,release_segment=released,
        resting_in_zone=resting,withdrawal_segment=any(x['label']=='withdraw' and 'finished_time' in x for x in stages),
        decision_end_s=e.get('sim_s'),last_sample_s=report['seconds']),
        strict=g['physical'],actor=agency,stop=dict(locked=stopped,interrupted=interrupted,
        receipts=report['receipts'],termination=e.get('termination')),hardware_spec=zone)
    (p/'layers.json').write_text(json.dumps(result,indent=2,allow_nan=False))
    return result


if __name__=='__main__':
    import sys
    for p in sys.argv[1:]:
        r=score(p)
        print(p,r['registered'],r['termination'],r['physical']['resting_in_zone'])
