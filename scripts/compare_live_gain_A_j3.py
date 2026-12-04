"""Compare one fixed-A gain candidate with three comparable baseline trials."""
import argparse
import copy
import json
from pathlib import Path
import numpy as np
from summarize_fixed_A_group_stationary import summarize


def full_metrics(path):
    m=json.loads((path/'metrics.json').read_text())
    e=json.loads((path/'execution.json').read_text())
    samples=[s for s in m['snapshots'] if s['phase'] in e['conditions']['phase_schema']]
    times=np.array([s['t'] for s in samples]);weights=np.diff(times,append=times[-1])
    errors=np.array([np.array(s['command_rad'])-s['actual_rad'] for s in samples])
    return dict(time_weighted_entire_A_rmse_rad=np.sqrt(np.average(errors**2,axis=0,weights=weights)).tolist(),
                entire_A_max_abs_error_rad=np.max(abs(errors),axis=0).tolist(),
                process_incremental_Z_peak_mm={phase:m['phases'][phase]['tcp']['incremental_tracking_peak_abs_m'][2]*1000
                    for phase in ('x_out','x_back','y_out','y_back')},
                phase_joint_response={phase:m['phases'][phase]['joint_response']
                    for phase in ('x_out','x_back','y_out','y_back')})


def compare(baseline_paths,candidate_path):
    baseline=summarize(baseline_paths)
    if not baseline['three_trial_comparable_baseline']:
        raise ValueError('Need three complete comparable baselines before candidate comparison')
    candidate=summarize([candidate_path])['trials'][0]
    if not candidate['execution_complete'] or not candidate['hold_checks_pass'] or not candidate['all_motor_states_enabled']:
        raise ValueError('Incomplete or abnormal candidate cannot establish efficacy')
    bc=copy.deepcopy(baseline['trials'][0]['conditions']);cc=copy.deepcopy(candidate['conditions'])
    bg=bc.pop('mit_gain_codes');cg=cc.pop('mit_gain_codes')
    before=bc.pop('right_J3_Kp_nominal');after=cc.pop('right_J3_Kp_nominal')
    if bc!=cc or before!=60.5 or after!=80 or bg['kd']!=cg['kd']:
        raise ValueError('Control conditions changed beyond reviewed J3Kp candidate')
    delta=[i for i,(a,b) in enumerate(zip(bg['kp'],cg['kp'])) if a!=b]
    if delta!=[2] or bg['kp'][2]!=495 or cg['kp'][2]!=655:
        raise ValueError('Not the single reviewed J3Kp change')
    full=[full_metrics(path) for path in baseline_paths];other=full_metrics(candidate_path)
    values=np.array([x['time_weighted_entire_A_rmse_rad'] for x in full])
    mean=np.mean(values,axis=0);spread=np.ptp(values,axis=0)
    cand=np.array(other['time_weighted_entire_A_rmse_rad']);pct=(mean-cand)/mean*100
    return dict(offline_only=True,execution_allowed=False,auto_accept=False,
        baseline=baseline,candidate=candidate,baseline_entire_A_metrics=full,candidate_entire_A_metrics=other,
        baseline_entire_A_rmse_mean_rad=mean.tolist(),baseline_entire_A_rmse_range_rad=spread.tolist(),
        entire_A_rmse_improvement_percent=pct.tolist(),
        J3_improvement_exceeds_baseline_range=bool(mean[2]-cand[2]>spread[2]),
        J3_reaches_20percent_reference=bool(pct[2]>=20),
        other_joints_10percent_RMSE_review=[i+1 for i in range(7) if i!=2 and pct[i]<-10],
        limitations=['Includes all nine trajectory phases, including holds; source timestamps are host receive times.',
                     '20percent is a reference and 10percent is review-only; neither substitutes for whole-arm safety/task review.',
                     'One candidate run is screening, not three-repeat validation or independent physical TCP accuracy.'])


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--baseline',type=Path,nargs=3,required=True)
    p.add_argument('--candidate',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();r=compare(a.baseline,a.candidate);text=json.dumps(r,indent=2)
    with a.output.open('x') as f:f.write(text+'\n')
    print(json.dumps({k:r[k] for k in ['entire_A_rmse_improvement_percent','J3_improvement_exceeds_baseline_range','J3_reaches_20percent_reference','other_joints_10percent_RMSE_review']},indent=2))
