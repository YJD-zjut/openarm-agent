"""Summarize bounded fixed-A trials; descriptive evidence, no hardware I/O."""
import argparse
import json
from pathlib import Path
import numpy as np


def summarize(paths):
    trials=[]
    for path in paths:
        e=json.loads((path/'execution.json').read_text())
        m=json.loads((path/'metrics.json').read_text())
        phases=m['phases'];samples=m['snapshots']
        expected=e['conditions']['phase_schema']
        complete=e['completed'] and all(x in phases for x in expected)
        def settled(phase):
            data=[x for x in samples if x['phase']==phase]
            data=[x for x in data if x['t']>=data[-1]['t']-2]
            return np.mean([x['actual_model_xyz_m'] for x in data],axis=0)*1000
        motion=[x for x in samples if x['phase'] in ('x_out','x_back','y_out','y_back')]
        # Equal sampling here is a descriptive complement to per-phase time-weighted metrics.
        errors=np.array([np.array(x['command_rad'])-x['actual_rad'] for x in motion])
        holds_ok=all(phases[x].get('holding',{}).get('sufficient_observation',False)
                     and max(phases[x]['holding']['joint_actual_span_rad'])<=.003
                     for x in expected if x.endswith('_hold'))
        trials.append(dict(source=str(path),source_sha256=m['source_sha256'],
            execution_complete=complete,hold_checks_pass=holds_ok,
            all_motor_states_enabled=all(x['motor_states']==[1]*7 for x in samples),
            conditions=e['conditions'],initial_actual_rad=e['observed_initial_actual_rad'],
            motion_rmse_rad=np.sqrt(np.mean(errors**2,axis=0)).tolist(),
            motion_max_error_rad=np.max(abs(errors),axis=0).tolist(),
            x_settled_delta_mm=(settled('x_out_hold')-settled('initial_hold')).tolist(),
            y_settled_delta_mm=(settled('y_out_hold')-settled('x_back_hold')).tolist(),
            return_residual_mm=(settled('y_back_hold')-settled('initial_hold')).tolist(),
            jacobian_ranking=m['jacobian_ranking']))
    if len({t['source_sha256'] for t in trials})!=len(trials):raise ValueError('Duplicate trial source')
    conditions_same=all(t['conditions']==trials[0]['conditions'] for t in trials)
    spans=np.ptp([t['initial_actual_rad'] for t in trials],axis=0)
    rmses=np.array([t['motion_rmse_rad'] for t in trials])
    return dict(offline_only=True,execution_allowed=False,trials=trials,
        identical_fixed_conditions=conditions_same,initial_actual_span_rad=spans.tolist(),
        start_comparability_review_triggered=bool(max(spans)>.003),
        descriptive_motion_rmse_mean_rad=np.mean(rmses,axis=0).tolist(),
        descriptive_motion_rmse_range_rad=np.ptp(rmses,axis=0).tolist(),
        three_trial_comparable_baseline=bool(len(trials)>=3 and conditions_same and max(spans)<=.003
            and all(t['execution_complete'] and t['hold_checks_pass'] and t['all_motor_states_enabled'] for t in trials)),
        limitations=['0.003 rad start spread is a comparability review trigger, not a safety limit.',
                     'FK is not independently measured TCP accuracy; no gain attribution from this summary.',
                     'Three-trial range is a small-sample descriptive fluctuation estimate, not a confidence bound.'])


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('trials',type=Path,nargs='+');p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();r=summarize(a.trials)
    serialized=json.dumps(r,indent=2)
    with a.output.open('x') as f:f.write(serialized+'\n')
    print(json.dumps({k:v for k,v in r.items() if k not in ('trials','limitations')},indent=2))
