"""Read-only. Match loaded interval timing and movement on the table to saved solves."""
from io import BytesIO
from pathlib import Path
import gzip
import json

import numpy as np
from model import axes
from .gap_audit import records
from .lower_history import table


def summary(tag):
    h, root, get = records(tag)
    events = [json.loads(x) for x in get('runtime.jsonl').splitlines()]
    ticks = [r for r in events if r['event'] == 'idle_interval']
    ms = np.array([(r['end_ns'] - r['begin_ns']) / 1.e6 for r in ticks])
    goal = np.array([r['requested_ms'] for r in ticks])
    assert len(ticks) and np.all(goal > 0) and min(ms) > 0
    assert all(round((r['finished_time'] - r['initial_time']) * 1000) == n
               for n, r in zip(goal, ticks))
    assert goal.sum() == h['loaded_wait']['ticks']
    windows = h['loaded_wait']['windows']
    timing = dict(intervals=len(ticks), integrated_ms=int(goal.sum()),
                  inside_interval_ms=float(ms.sum()), wall_per_ms=float(ms.sum()/goal.sum()),
                  over_interval=int((ms > goal).sum()),
                  max_lag_ms=max(w['max_lag_ms'] for w in windows),
                  max_unintegrated_ms=max(w['unintegrated_ms'] for w in windows))
    out = []
    rows = json.loads((Path(__file__).parent / ('OF'+tag) / 'lower.json').read_bytes())
    wanted = {}
    for i, r in enumerate(rows):
        assert root.name == r['run'] and r['tag'] == tag
        for t in range(r['t0_ms'], r['t1_ms']):
            assert t not in wanted
            wanted[t] = i
    traces = [[] for _ in rows]
    with gzip.GzipFile(fileobj=BytesIO(get('solve.jsonl.gz'))) as f:
        for line in f:
            t = round(float(line.split(b'"solve_s":', 1)[1].split(b',', 1)[0]) * 1000)
            if t not in wanted:
                continue
            i = wanted[t]
            x = json.loads(line)
            if x['target'] != rows[i]['target']:
                continue
            assert x['run'] == root.name and x['frame'] == 'world' and x['stage'] == 'lower'
            assert t == rows[i]['t0_ms'] + len(traces[i])
            traces[i].append(x)
    for r, trace in zip(rows, traces):
        assert len(trace) == r['t1_ms'] - r['t0_ms'] >= 450
        at = next((i for i, x in enumerate(trace) if table(x)), None)
        obj = dict(operation=r['operation'], target=r['target'], first_contact_in_lower_ms=at)
        if at is not None:
            move = (np.array([v['xyz_m'] for v in trace[at:]]) - trace[at]['xyz_m']) @ axes
            shear = [sum((np.array(c['force_N']) for c in table(x) if c['force_N']),
                         np.zeros(3)) @ axes for x in trace[-450:]]
            obj.update(object_plane_mm=float(1000 * np.linalg.norm(move[:, :2], axis=1).max()),
                       mean_table_tangent_N=float(np.mean(np.linalg.norm(np.array(shear)[:, :2], axis=1))),
                       mean_table_vertical_per_weight=r['dwell_table_mean_N']/r['weight_N'])
        out.append(obj)
    return dict(tag=tag, run=root.name, timing=timing, lower=out,
                scope='Max in-plane shift from first table solve through last lower solve. '
                      'Wall time inside loaded intervals only. Different autonomous histories.')


if __name__ == '__main__':
    import sys
    print(json.dumps([summary(t) for t in sys.argv[1:]], allow_nan=False, indent=1))
