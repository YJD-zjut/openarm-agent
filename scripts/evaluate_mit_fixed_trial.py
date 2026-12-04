#!/usr/bin/env python3
"""Offline multiphase whole-arm metrics; no hardware or approval interface."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import numpy as np
from analyze_whole_arm_sync import snapshots, phase_metrics, return_residual, cartesian_metrics, observation_drift

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
from controllers.serial_chain_kinematics import SerialChainKinematics


def encoding_profile(report):
    if report.get('mode') != 'parameter_queries_only':
        raise ValueError('Require raw parameter-read report')
    ranges = {}
    for j in range(1,8):
        p = report['motors'][str(j)]
        if p['CTRL_MODE']['value'] != 1 or p['PMAX']['value'] != 12.5:
            raise ValueError('Unsupported mode/position range; do not silently decode')
        vmax, tmax = p['VMAX']['value'], p['TMAX']['value']
        if any(v is None or not np.isfinite(v) or v <= 0 for v in (vmax,tmax)):
            raise ValueError('Missing/invalid encoding range')
        ranges[j] = (vmax,tmax)
    return ranges


def evaluate(rows, ranges, kin):
    samples, rejected = snapshots(rows, ranges, period=.02, max_age=.025)
    if not samples:
        raise ValueError('No complete bounded-age seven-joint snapshots')
    for s in samples:
        s['command_model_xyz_m'] = kin.forward(s['command_rad'])[:3,3].tolist()
        s['actual_model_xyz_m'] = kin.forward(s['actual_rad'])[:3,3].tolist()
    phases = list(dict.fromkeys(s['phase'] for s in samples))
    metrics, contribution = {}, []
    for phase in phases:
        data = [s for s in samples if s['phase']==phase]
        q = np.array([s['actual_rad'] for s in data])
        e = np.array([s['command_rad'] for s in data])-q
        weight = np.diff([s['t'] for s in data]+[data[-1]['t']])
        rmse = np.sqrt(np.average(e**2, axis=0, weights=weight)) if sum(weight)>0 else None
        item = dict(duration_sec=data[-1]['t']-data[0]['t'], sample_count=len(data),
                    time_weighted_rmse_rad=rmse.tolist() if rmse is not None else None,
                    max_abs_error_rad=np.max(abs(e),axis=0).tolist(),
                    initial_reference_error_rad=e[0].tolist(), final_error_rad=e[-1].tolist(),
                    joint_delta_rad=(q[-1]-q[0]).tolist(),
                    tcp=cartesian_metrics(samples,phase),
                    all_motor_states_enabled=all(s['motor_states']==[1]*7 for s in data))
        actual_xyz = np.array([s['actual_model_xyz_m'] for s in data])
        reference_xyz = np.array([s['command_model_xyz_m'] for s in data])
        actual_delta = actual_xyz-actual_xyz[0]
        reference_delta = reference_xyz-reference_xyz[0]
        item['tcp']['actual_peak_displacement_abs_m'] = np.max(abs(actual_delta),axis=0).tolist()
        item['tcp']['reference_peak_displacement_abs_m'] = np.max(abs(reference_delta),axis=0).tolist()
        item['tcp']['incremental_tracking_peak_abs_m'] = np.max(abs(actual_delta-reference_delta),axis=0).tolist()
        if phase.endswith(('_out','_back')) or phase=='motion':
            hold = phase+'_hold' if phase+'_hold' in phases else 'post_publish'
            item['joint_response'] = phase_metrics(samples,phase,hold)
            delays = [m['response_latency_sec'] for m in item['joint_response']
                      if m['excited'] and m['response_latency_sec'] is not None]
            item['observable_latency_spread_sec'] = max(delays)-min(delays) if len(delays)>1 else None
            # First-order task contribution, with cancellation retained separately in FK.
            for s in data:
                error = np.array(s['command_rad'])-np.array(s['actual_rad'])
                contribution.append(kin.numerical_jacobian(np.array(s['actual_rad']))[:3,:]*error)
        if phase.endswith('_hold') or phase=='post_publish':
            item['holding'] = observation_drift(samples,phase,required_duration=10)
        metrics[phase] = item
    directions = {}
    for phase in phases:
        if not phase.endswith('_out') or phase[:-4]+'_back' not in metrics:
            continue
        label = phase[:-4]
        a,b = metrics[phase],metrics[label+'_back']
        directions[label] = dict(
            forward_return_increment_sum_rad=(np.array(a['joint_delta_rad'])+np.array(b['joint_delta_rad'])).tolist(),
            rmse_forward_minus_reverse_rad=(np.array(a['time_weighted_rmse_rad'])-np.array(b['time_weighted_rmse_rad'])).tolist(),
            return_residual=return_residual(samples,'initial_hold',label+'_back_hold'))
    rank = []
    if contribution:
        c = np.array(contribution)
        xy = np.sqrt(np.mean(np.sum(c[:,:2,:]**2,axis=1),axis=0))*1000
        z = np.sqrt(np.mean(c[:,2,:]**2,axis=0))*1000
        rank = sorted([dict(joint=j+1, xy_first_order_rms_mm=xy[j], z_first_order_rms_mm=z[j])
                       for j in range(7)], key=lambda r:r['xy_first_order_rms_mm'], reverse=True)
    return dict(offline_only=True, execution_allowed=False, rejected_snapshots=rejected,
                phases=metrics, direction_comparison=directions, jacobian_ranking=rank,
                snapshots=samples, auto_pass=False,
                limitations=['Host receive timestamps, bounded-age snapshots, no interpolation of missing feedback.',
                             'Latency is a threshold estimate; unobservable response is null, never zero.',
                             'Jacobian ranks first-order error contribution, not causal gain sensitivity.',
                             'SDK effort is uncalibrated telemetry; FK is not true measured TCP accuracy.',
                             'Requires external execution status, phase completeness, initial-state and condition review.'])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('capture',type=Path)
    p.add_argument('--ranges',type=Path,required=True)
    p.add_argument('--urdf',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a = p.parse_args()
    raw = a.capture.read_bytes()
    rows = [json.loads(l) for l in raw.splitlines() if l.strip()] if a.capture.suffix=='.jsonl' else json.loads(raw)['rows']
    result = evaluate(rows,encoding_profile(json.loads(a.ranges.read_text())),
                      SerialChainKinematics.from_urdf_file(a.urdf,'right'))
    result.update(source=str(a.capture), source_sha256=hashlib.sha256(raw).hexdigest(),
                  ranges_sha256=hashlib.sha256(a.ranges.read_bytes()).hexdigest(),
                  urdf_sha256=hashlib.sha256(a.urdf.read_bytes()).hexdigest())
    with a.output.open('x') as out:
        json.dump(result,out,indent=2,allow_nan=False)
    print(f"{len(result['snapshots'])} snapshots; {a.output}; no automatic pass")


if __name__=='__main__':
    main()
