"""One already-authorized J3Kp80 screening A trial; never starts the next trial."""
import argparse
import hashlib
import json
from pathlib import Path
from run_v4_A_baseline_round_20261109 import run, ROOT, OUT, RANGES, MANIFEST, PYTHON
from summarize_fixed_A_group_stationary import summarize
from compare_live_gain_A_j3 import compare

def main():
    p=argparse.ArgumentParser();p.add_argument('--index',type=int,choices=[1,2],required=True);a=p.parse_args()
    group=json.loads((OUT/'A_baseline_group.json').read_text());assert group['three_trial_comparable_baseline']
    start=OUT/'conditioned_A_start.json';name=f'v4_J3_candidate80_20261109_{a.index:02d}'
    plan=OUT/f'{name}_plan.json';log=ROOT/'logs'/name
    run([PYTHON,'scripts/prepare_fixed_mit_A_j3_v4.py','--output',str(plan),'--start-state',str(start),
         '--trial-id',name,'--role','candidate','--j3-kp','80','--record-start-differences',
         '--deployment-manifest',str(MANIFEST)],OUT/f'{name}_prepare.txt')
    digest=hashlib.sha256(plan.read_bytes()).hexdigest()
    run([PYTHON,'scripts/run_fixed_mit_A_ready.py','--plan',str(plan),'--approved-sha256',digest,
         '--ranges',str(RANGES),'--output-dir',str(log),'--execute'],OUT/f'{name}_execution.txt')
    assert json.loads((log/'execution.json').read_text())['completed']
    run([PYTHON,'scripts/evaluate_mit_fixed_trial.py',str(log/'raw_can.jsonl'),'--ranges',str(RANGES),
         '--urdf',str(ROOT/'generated/v10_bimanual_stock_gravity.urdf'),'--output',str(log/'metrics.json')],OUT/f'{name}_evaluation.txt')
    item=summarize([log])['trials'][0];assert item['hold_checks_pass'] and item['all_motor_states_enabled']
    c=compare([Path(t['source']) for t in group['trials']],log)
    (OUT/f'candidate{a.index}_comparison.json').write_text(json.dumps(c,indent=2)+'\n')
    print(json.dumps({k:c[k] for k in ['entire_A_rmse_improvement_percent','J3_improvement_exceeds_baseline_range','J3_reaches_20percent_reference','other_joints_10percent_RMSE_review']},indent=2))

if __name__=='__main__':main()
