"""Check the reporting clock against the original pre-integration TCP samples.

Equality is a value match only. It does not date the camera, prove an
implementation delay, or measure robot tracking error.
"""
from collections import Counter
import json
import math
import os
import re
from pathlib import Path
import sys

from .panda import mm, read_subset


def inspect(root):
    run, data, meta = read_subset(root)

    def records(path):
        return list(map(json.loads, data[f'{run}/{path}'].splitlines()))

    ledger, = [k.split("/")[1] for k in data if re.fullmatch(r"[a-f0-9]{32}/[a-f0-9]{32}\.jsonl", k)]
    receipts = [e['result'] for e in records(ledger)
                if e['kind'] == 'receipt' and e['result'].get('execution')]
    ops = records('control/audit.jsonl')
    assert [r['execution'] for r in receipts] == [o['receipt']['execution'] for o in ops[1:]]
    by_origin = {(o['receipt']['execution'], o['revision']): o for o in ops}
    matches = {}
    for row in records('evaluation/a11.jsonl'):
        op = by_origin[tuple(row['key'])]
        step = op['start'] + row['index'][0]
        k = row['index'][1]
        packet = matches.setdefault(step, {})
        assert k not in packet and op['width'] == 25
        assert row['terminal'] == (k == 26)
        assert abs(row['time'] - ((step-1)*.05 + (k-1)*.002)) < 1e-8
        packet[k] = row

    def compare(step, time, pos):
        packet = matches[step]
        assert abs(step*.05 - time) < 1e-8 and set(range(1, 26)) <= packet.keys()
        same = [k for k, v in packet.items() if v['tcp'] == pos]
        result = dict(step=step, stamp_s=time, exact_indices=same,
                      stamp_minus_match_ms=[round((time - packet[k]['time'])*1000, 6) for k in same])
        if 26 in packet:
            result['terminal_difference_mm'] = mm(math.dist(pos, packet[26]['tcp']))
        return result

    ends = {}
    for r, op in zip(receipts, ops[1:]):
        b = r['body']
        assert b['steps'] == op['end'] and b['time'] == r['physical_feedback']['end_s']
        assert b['time'] == r.get('measured_time', b['time'])
        ends[r['execution']] = compare(op['end'], b['time'], b['eef'])
    sampled = [compare(e['step'], e['sim'], e['eef'])
               for e in records('clock.jsonl') if e['kind'] == 'sample']
    assert len({s['step'] for s in sampled}) == len(sampled)
    def counts(rows):
        return dict(Counter(','.join(map(str, r['exact_indices'])) or 'none' for r in rows))
    return dict(run=run, subset=meta['subset_sha256'], receipt_values=counts(ends.values()),
                sample_values=counts(sampled), receipts=ends, samples=sampled)


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('requires assertions')
    rows = {Path(p).name: inspect(Path(p)) for p in sys.argv[1:]}
    (Path(os.environ['R04_OUTPUT'])/'result.json').write_text(json.dumps(rows, indent=2))
    for tag, row in rows.items():
        print(tag, row['receipt_values'], row['sample_values'],
              'max terminal mm', max(r['terminal_difference_mm'] for r in row['receipts'].values()))
