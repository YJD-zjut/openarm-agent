#!/usr/bin/env python3
"""Offline velocity integration against position, with explicit zero-bin sensitivity."""
import argparse
import json
from pathlib import Path
import hashlib
import numpy as np
from scipy.integrate import cumulative_trapezoid
from analyze_mit_tracking_offline import decode_command,decode_feedback


def consistency(t,q,v,bias):
    t,q,v=map(lambda x:np.asarray(x,float),(t,q,v))
    if len(t)<2 or not (len(t)==len(q)==len(v)) or np.any(np.diff(t)<=0):
        raise ValueError('Need time-ordered position/velocity samples')
    position_delta=q-q[0]
    raw=cumulative_trapezoid(v,t,initial=0)
    adjusted=cumulative_trapezoid(v-bias,t,initial=0)
    return dict(position_delta_rad=float(position_delta[-1]),raw_velocity_integral_rad=float(raw[-1]),
                static_median_velocity_bias_rad_s=float(bias),
                bias_sensitivity_integral_rad=float(adjusted[-1]),
                raw_integral_end_residual_rad=float(raw[-1]-position_delta[-1]),
                bias_sensitivity_end_residual_rad=float(adjusted[-1]-position_delta[-1]),
                max_position_step_rad=float(max(abs(np.diff(q)))),
                max_reported_speed_rad_s=float(max(abs(v))),
                max_sample_gap_sec=float(max(np.diff(t))))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('capture',type=Path); p.add_argument('--output',type=Path,required=True)
    a=p.parse_args(); raw=a.capture.read_bytes(); rows=[json.loads(x) for x in raw.splitlines()]
    ranges={1:(45,54),2:(45,54),3:(10,28),4:(10,28),5:(30,10),6:(30,10),7:(30,10)}
    report=dict(offline_only=True,source_sha256=hashlib.sha256(raw).hexdigest(),joints={},
        note='Subtracting static median is an OFFLINE sensitivity analysis of zero-bin bias, not a firmware correction, calibrated velocity or controller compensation. Window smoothing can reduce true instantaneous peaks.')
    for j in range(1,8):
        samples=[dict(t=r['t'],phase=r['phase'],**decode_feedback(bytes.fromhex(r['data']),*ranges[j],j))
                 for r in rows if r['id']==j+16 and len(bytes.fromhex(r['data']))==8]
        initial=[r for r in samples if r['phase']=='preflight']; motion=[r for r in samples if r['phase']=='reentry']
        if not initial or len(motion)<2: raise ValueError('Missing initial or motion phase')
        bias=float(np.median([r['v'] for r in initial]))
        result=consistency([r['t'] for r in motion],[r['q'] for r in motion],[r['v'] for r in motion],bias)
        cmds=[dict(t=r['t'],**decode_command(bytes.fromhex(r['data']),*ranges[j]))
              for r in rows if r['id']==j and r['phase']=='reentry' and len(bytes.fromhex(r['data']))==8]
        result.update(reference_increment_rad=cmds[-1]['q']-cmds[0]['q'],
                      max_reference_step_rad=max(abs(b['q']-c['q']) for c,b in zip(cmds,cmds[1:])),
                      gain_codes=sorted({(r['kp_code'],r['kd_code']) for r in cmds}),
                      target_velocity_codes=sorted({r['v_code'] for r in cmds}),
                      feedback_states=sorted({r['state'] for r in motion}))
        report['joints'][str(j)]=result
    with a.output.open('x') as f: json.dump(report,f,indent=2)
    print(json.dumps(report['joints']['4'],indent=2))


if __name__=='__main__': main()
