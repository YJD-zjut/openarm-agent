"""Narrow diagnostic preflight for the historical, near-hanging baseline."""

import math


def review(samples, *, other_sources=False):
    if other_sources:
        raise ValueError('Another command source or active goal exists')
    if len(samples) < 20 or samples[-1]['time'] - samples[0]['time'] < 2.0:
        raise ValueError('Insufficient baseline duration')
    for row in samples:
        for key, size in [('q', 7), ('reference', 7), ('both_arms', 14)]:
            if len(row[key]) != size or not all(math.isfinite(v) for v in row[key]):
                raise ValueError('Missing or nonfinite joint feedback')
        if max(abs(v) for v in row['both_arms']) > .25:
            raise ValueError('This check only permits the reviewed near-hanging posture')
        if max(abs(a-b) for a, b in zip(row['q'], row['reference'])) > .0008:
            raise ValueError('Actual/reference gap is not negligible')
        if not row['ages'] or any(not math.isfinite(v) or not 0 <= v <= .25 for v in row['ages']):
            raise ValueError('Feedback stale')
    for index in range(7):
        actual = [row['q'][index] for row in samples]
        reference = [row['reference'][index] for row in samples]
        if max(actual)-min(actual) > .0008 or max(reference)-min(reference) > 1e-6:
            raise ValueError('Baseline is moving or reference is changing')
    for field in ['actual_stamp', 'reference_stamp']:
        stamps = [row[field] for row in samples]
        if any(b <= a or b-a > .25 for a, b in zip(stamps, stamps[1:])):
            raise ValueError('Source timestamps are not advancing reliably')
    return list(samples[-1]['reference'])
