#!/usr/bin/env python3
"""Compare offline trial summaries without authorizing a gain change or motion."""
import argparse
import json
import math
from pathlib import Path
from statistics import mean

from analyze_whole_arm_sync import compare_conditions


def summarize(group):
    if len(group) < 2:
        raise ValueError('At least two trials per group are required')
    if len({trial['source_sha256'] for trial in group}) != len(group):
        raise ValueError('Repeated use of the same source is not a repeated trial')
    reference = group[0]['conditions']
    comparisons = [compare_conditions(reference, t['conditions']) for t in group[1:]]
    if any(not c['comparable_without_change_evidence'] for c in comparisons):
        raise ValueError('Within-group conditions missing or inconsistent')
    joints = {}
    for j in range(1, 8):
        values = [t['joint_metrics'][j-1] for t in group]
        if any(v['joint'] != j for v in values):
            raise ValueError('Joint ordering mismatch')
        item = {}
        for key in ('motion_rmse_rad', 'motion_max_abs_error_rad', 'response_latency_sec', 'overshoot_vs_final_reference_rad', 'hold_end_error_rad'):
            numbers = [v[key] for v in values]
            item[key] = None if any(n is None or not math.isfinite(n) for n in numbers) else {
                'mean': mean(numbers), 'range': [min(numbers), max(numbers)]}
        item['excited_all_trials'] = all(v['excited'] for v in values)
        joints[str(j)] = item
    cartesian = [t.get('cartesian_motion', {}) for t in group]
    drifts = [t.get('observation_drift', {}) for t in group]
    fk_vector_rmse = [v.get('vector_rmse_m') for v in cartesian]
    drift_spans = [v.get('model_actual_axis_span_m') for v in drifts]
    return {'trial_count': len(group), 'sources': [t['source_sha256'] for t in group], 'joints': joints,
            'model_fk_vector_rmse_m': (None if any(v is None for v in fk_vector_rmse) else
                                       {'mean': mean(fk_vector_rmse), 'range': [min(fk_vector_rmse), max(fk_vector_rmse)]}),
            'drift_axis_spans_m': drift_spans if all(v is not None for v in drift_spans) else None,
            'all_motion_samples_continuous': all(v.get('continuous', False) for v in cartesian),
            'all_drift_observations_sufficient': all(v.get('sufficient_observation', False) for v in drifts)}


def compare(baseline, candidate):
    base = summarize(baseline)
    other = summarize(candidate)
    if set(base['sources']) & set(other['sources']):
        raise ValueError('Baseline and candidate cannot share the same capture')
    gate = compare_conditions(baseline[0]['conditions'], candidate[0]['conditions'])
    return {'baseline': base, 'candidate': other, 'conditions_gate': gate,
            'comparison_authorized': False,
            'reason': 'Descriptive only: candidate source diff, single-parameter evidence, safety and task acceptance require review.'}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--baseline', type=Path, nargs='+', required=True)
    p.add_argument('--candidate', type=Path, nargs='+', required=True)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    def load(paths):
        trials = []
        for path in paths:
            manifest = json.loads(path.read_text())
            analysis_path = Path(manifest['analysis'])
            if not analysis_path.is_absolute():
                analysis_path = path.parent / analysis_path
            analysis = json.loads(analysis_path.read_text())
            if not analysis.get('offline_only') or manifest['source_sha256'] != analysis['source_sha256']:
                raise ValueError('Manifest source hash does not match offline analysis')
            analysis['conditions'] = manifest['conditions']
            trials.append(analysis)
        return trials
    result = compare(load(args.baseline), load(args.candidate))
    with args.output.open('x') as out:
        json.dump(result, out, indent=2, allow_nan=False)


if __name__ == '__main__':
    main()
