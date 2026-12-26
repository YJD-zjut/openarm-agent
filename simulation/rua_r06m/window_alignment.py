"""Offline evaluator only. No nearest-state substitution or contact input to policy."""
import gzip
import json
import os
from pathlib import Path

import numpy as np


def exact(source, body, rows):
    joint = body['joints']['position']
    if (not joint or body['state_id'] != source['state_id']
            or source['snapshot_id'] != source['state_id']
            or source['time_s'] != body['time_s']):
        return None
    matches = [r for r in rows if r['t'] == source['time_s']]
    if not matches or any(row['qpos'][:len(joint)] != joint for row in matches):
        return None
    # An action end and a final answer can coincide. Require physical agreement.
    if any(row != matches[0] for row in matches):
        return None
    return matches[0]


def audit(out):
    from plan import PADS
    job = out.parent / 'M05-R06JOINCHANGE2'
    run = Path('runs') / (job/'run').read_text()
    def read(name):
        return json.loads((run/name).read_bytes())
    cmp = json.loads((job/'comparison.json').read_bytes())['comparison']
    assert cmp['run'] == run.name
    window = read('window.json')
    rows = [*window['T0'], window['T1'], window['T2']]
    src = cmp['second']['source']
    sid = src['snapshot_id']
    frame = read(sid+'.json')
    assert frame['snapshot_id'] == sid and src['camera'] in frame['frames']
    body = read(sid+'.body.json')['measurement']
    end = exact(src, body, rows)
    assert end is not None and not end['locked']
    assert exact(dict(src, time_s=src['time_s']+.001), body, rows) is None
    assert exact(dict(src, state_id='other'), body, rows) is None
    clash = dict(end, contacts=[])
    assert exact(src, body, rows+[clash]) is None
    assert exact(src, body, [dict(end,qpos=[0.5]+end['qpos'][1:])]) is None
    assert exact(src, body, [window['T2']]) is None
    addr = read('layout.json')['block0']
    assert addr == len(body['joints']['position'])
    def pads(row):
        return {name for pair in row['contacts'] if 'block0' in pair for name in pair} - {'block0'}
    assert pads(end) == PADS
    with np.load(run/'physics.npz') as z:
        t=z['time']
        start,=np.flatnonzero(t==cmp['first']['source']['time_s'])
        prior=np.flatnonzero(t<end['t'])[-1]
        assert prior+1==end['sample']
        pos=z['qpos'][:,addr:addr+3]
    xyz=np.array(end['qpos'][addr:addr+3])
    with gzip.open(run/'sweep.jsonl.gz','rt') as f:
        fields=json.loads(next(f))
        row,=[v for v in map(json.loads,f) if v[0]==end['t']]
    gaps={a:1000*v for (a,b),v in zip(fields,row[1:],strict=True) if b=='block0' and a in PADS}
    assert gaps.keys()==PADS and max(gaps.values())<0
    result=dict(run=run.name,state=sid,t=end['t'],coincident_windows=sum(x==end for x in rows),
                prior_age_ms=1000*(end['t']-t[prior]),prior_to_exact_um=((xyz-pos[prior])*1e6).tolist(),
                physical_delta_mm=((xyz-pos[start])*1000).tolist(),preintegration_pad_gap_mm=gaps,
                same_instant_contacts=end['contacts'],negative_controls=5,
                post_answer_observation=dict(t=window['T2']['t'],contacts=window['T2']['contacts']),
                policy_access=False)
    (out/'result.json').write_text(json.dumps(result,indent=2))
    print(result)


if __name__ == '__main__':
    audit(Path(os.environ['R04_OUTPUT']))
