"""Offline-only directional/effort diagnostics from the matched J3 round."""
import argparse
import hashlib
import json
import math
from pathlib import Path
from statistics import mean
from analyze_mit_tracking_offline import decode_command,decode_feedback
from evaluate_mit_fixed_trial import encoding_profile

PHASES=['initial_hold','x_out_hold','x_back_hold','y_out_hold','y_back_hold']

def analyze(path, ranges):
    commands={};pairs={j:[] for j in range(1,8)};rejected=0
    for line in path.open():
        r=json.loads(line);j=r['id'];data=bytes.fromhex(r['data'])
        if len(data)!=8:continue
        if 1<=j<=7 and data[:7]!=b'\xff'*7:commands[j]=(r['t'],decode_command(data,*ranges[j]))
        elif 17<=j<=23:
            j-=16;a=decode_feedback(data,*ranges[j],j)
            if j not in commands or not 0<=r['t']-commands[j][0]<=.025:
                rejected+=1;continue
            c=commands[j][1];error=c['q']-a['q'];p=c['kp']*error;d=c['kd']*(c['v']-a['v'])
            pairs[j].append(dict(t=r['t'],phase=r['phase'],c=c,a=a,error=error,p=p,d=d,total=p+d+c['ff']))
    out={'source':str(path),'source_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'unpaired_feedback':rejected,'joints':{}}
    for j,rows in pairs.items():
        assert rows
        item={'phases':{},'state_codes':sorted({r['a']['state'] for r in rows}),
              'max_abs_ff_sdk':max(abs(r['c']['ff']) for r in rows),
              'ff_code_bounds':[min(r['c']['ff_code'] for r in rows),max(r['c']['ff_code'] for r in rows)],
              'max_abs_reconstructed_PD_plus_FF_sdk':max(abs(r['total']) for r in rows),
              'max_abs_feedback_effort_sdk':max(abs(r['a']['effort']) for r in rows),
              'max_mos_reported':max(r['a']['mos'] for r in rows),'max_rotor_reported':max(r['a']['rotor'] for r in rows),
              'velocity_target_codes':sorted({r['c']['v_code'] for r in rows}),
              'paired_effort_MAE_sdk':mean(abs(r['total']-r['a']['effort']) for r in rows)}
        for phase in PHASES:
            a=[r for r in rows if r['phase']==phase];assert a
            tail=[r for r in a if r['t']>=a[-1]['t']-2]
            item['phases'][phase]={
                'reference_mean_rad':mean(r['c']['q'] for r in tail),'actual_mean_rad':mean(r['a']['q'] for r in tail),
                'error_mean_rad':mean(r['error'] for r in tail),'P_mean_sdk':mean(r['p'] for r in tail),
                'D_mean_sdk':mean(r['d'] for r in tail),'FF_mean_sdk':mean(r['c']['ff'] for r in tail),
                'predicted_total_mean_sdk':mean(r['total'] for r in tail),'feedback_effort_mean_sdk':mean(r['a']['effort'] for r in tail),
                'actual_tail_span_rad':max(r['a']['q'] for r in tail)-min(r['a']['q'] for r in tail)}
        start=item['phases']['x_back_hold'];end=item['phases']['y_out_hold'];back=item['phases']['y_back_hold']
        item['Y_semantics']={'out_reference_delta_rad':end['reference_mean_rad']-start['reference_mean_rad'],
            'out_actual_delta_rad':end['actual_mean_rad']-start['actual_mean_rad'],
            'out_end_error_rad':end['error_mean_rad'],'back_end_error_rad':back['error_mean_rad'],
            'direction_error_separation_rad':back['error_mean_rad']-end['error_mean_rad'],
            'same_A_reference_return_difference_rad':back['reference_mean_rad']-start['reference_mean_rad'],
            'same_A_actual_history_difference_rad':back['actual_mean_rad']-start['actual_mean_rad']}
        out['joints'][str(j)]=item
    return out

def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    base=Path('results/mit_daily_20261109/v4_round');profile=Path('results/mit_daily_20261109/encoding_startup.json')
    ranges=encoding_profile(json.loads(profile.read_text()))
    names=[f'v4_A_baseline_20261109_{i:02d}' for i in (1,2,3)]+[f'v4_J3_candidate80_20261109_{i:02d}' for i in (1,2)]
    trials=[analyze(Path('logs')/name/'raw_can.jsonl',ranges) for name in names]
    report={'offline_only':True,'hardware_IO':False,'profile_source':str(profile),'profile_sha256':hashlib.sha256(profile.read_bytes()).hexdigest(),
            'trials':trials,'limitations':['Latest-command asynchronous pairing <=25ms, host receive timestamps.',
            'SDK effort and reconstructed PD+FF are not independently calibrated physical shaft torque.',
            'No FF field saturation does not exclude internal current/torque limits.',
            'Directional holds occur at different poses; do not uniquely identify friction or gravity from their difference.']}
    with a.output.open('x') as f:json.dump(report,f,indent=2)
    for t in trials:
        print(Path(t['source']).parent.name)
        for j in ('2','3','4'):
            x=t['joints'][j];print('J'+j,json.dumps({'Y':x['Y_semantics'],'ffmax':x['max_abs_ff_sdk'],'predictedmax':x['max_abs_reconstructed_PD_plus_FF_sdk'],'effortmax':x['max_abs_feedback_effort_sdk'],'effortMAE':x['paired_effort_MAE_sdk'],'temp':[x['max_mos_reported'],x['max_rotor_reported']]}))

if __name__=='__main__':main()
