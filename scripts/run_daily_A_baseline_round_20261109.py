"""One precondition and at most three original-gain A baselines; stop on any failure."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path
import time

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'results/mit_daily_20261109'
MANIFEST=ROOT/'generated/stage3_j2_j3_gain_interface_20261109/staging/manifest.json'
RANGES=OUT/'encoding_startup.json'
PYTHON='/usr/bin/python3'

def run(args, log):
    with log.open('x') as handle:
        result=subprocess.run(args,cwd=ROOT,stdout=handle,stderr=subprocess.STDOUT)
    if result.returncode:
        raise RuntimeError(f'Command stopped ({result.returncode}); see {log}')

def capture_start(name):
    raw=OUT/f'{name}.jsonl'
    run([PYTHON,'scripts/collect_mit_passive.py','--duration','3','--output',str(raw)],OUT/f'{name}_capture_output.txt')
    sys.path.insert(0,str(ROOT/'scripts'))
    from analyze_mit_tracking_offline import decode_command,decode_feedback
    rows=[json.loads(line) for line in raw.open()]
    state=dict(actual_rad=[],reference_rad=[],captured_wall_time=time.time(),source=str(raw),
        source_sha256=hashlib.sha256(raw.read_bytes()).hexdigest(),approach_history=[
        'j3_daily_entry_20261109_01_aborted','j3_remaining_entry_20261109_01_completed','daily_A_precondition_completed'])
    for j in range(1,8):
        ranges=(45,54) if j<=2 else (10,28) if j<=4 else (30,10)
        a=[decode_feedback(bytes.fromhex(r['data']),*ranges,j) for r in rows if r['id']==j+16 and len(bytes.fromhex(r['data']))==8]
        c=[decode_command(bytes.fromhex(r['data']),*ranges) for r in rows if r['id']==j and len(bytes.fromhex(r['data']))==8]
        assert a and c and {x['state'] for x in a}=={1}
        assert max(x['q'] for x in a)-min(x['q'] for x in a)<=.003
        assert len({x['q'] for x in c})==1
        assert {x['kp_code'] for x in c}=={[540,540,495,475,108,163,108][j-1]}
        assert {x['kd_code'] for x in c}=={[2293,2129,1638,1474,655,573,491][j-1]}
        state['actual_rad'].append(a[-1]['q']);state['reference_rad'].append(c[-1]['q'])
    path=OUT/f'{name}.json';path.write_text(json.dumps(state,indent=2)+'\n');return path

def trial(name, role, start):
    plan=OUT/f'{name}_plan.json';log=ROOT/'logs'/name
    run([PYTHON,'scripts/prepare_fixed_mit_A_j3_live.py','--output',str(plan),'--start-state',str(start),
        '--trial-id',name,'--role',role,'--deployment-manifest',str(MANIFEST)],OUT/f'{name}_prepare.txt')
    digest=hashlib.sha256(plan.read_bytes()).hexdigest()
    run([PYTHON,'scripts/run_fixed_mit_A_task_metrics.py','--plan',str(plan),'--approved-sha256',digest,
        '--ranges',str(RANGES),'--output-dir',str(log),'--execute'],OUT/f'{name}_execution.txt')
    execution=json.loads((log/'execution.json').read_text())
    assert execution['completed']
    run([PYTHON,'scripts/evaluate_mit_fixed_trial.py',str(log/'raw_can.jsonl'),'--ranges',str(RANGES),
        '--urdf',str(ROOT/'generated/v10_bimanual_stock_gravity.urdf'),'--output',str(log/'metrics.json')],OUT/f'{name}_evaluation.txt')
    from summarize_fixed_A_group_stationary import summarize
    item=summarize([log])['trials'][0]
    assert item['execution_complete'] and item['hold_checks_pass'] and item['all_motor_states_enabled'], 'Trial hold/validity failure'
    if role=='baseline':
        assert not execution.get('start_comparability_review'), 'Start differs from newly frozen baseline group'
    return log

def main():
    sys.path.insert(0,str(ROOT/'scripts'))
    report=dict(completed=False,gain_change=False,automatic_retry=False,allowed_trials={'precondition':1,'baseline':3},completed_logs=[])
    target=OUT/'A_round_outcome.json'
    assert not target.exists()
    try:
        log=trial('daily_A_precondition_20261109_01','precondition',OUT/'current_A_start_after_remaining_entry.json')
        report['completed_logs'].append(str(log));target.write_text(json.dumps(report,indent=2)+'\n')
        start=capture_start('conditioned_A_start')
        paths=[]
        for i in range(1,4):
            log=trial(f'daily_A_baseline_20261109_{i:02d}','baseline',start)
            paths.append(log);report['completed_logs'].append(str(log));target.write_text(json.dumps(report,indent=2)+'\n')
        from summarize_fixed_A_group_stationary import summarize
        group=summarize(paths)
        (OUT/'A_baseline_group.json').write_text(json.dumps(group,indent=2)+'\n')
        assert group['three_trial_comparable_baseline'], 'Baseline group not comparable'
        report['completed']=True
    except Exception as exc:
        report['fault']=str(exc)
    finally:
        report['ended_wall_time']=time.time();target.write_text(json.dumps(report,indent=2)+'\n')
        print(json.dumps(report,indent=2),flush=True)
    return 0 if report['completed'] else 1

if __name__=='__main__':
    raise SystemExit(main())
