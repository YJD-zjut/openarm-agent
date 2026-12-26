"""Separate diagnostic. Keep the upstream exact check intact."""
from collections import defaultdict
from pathlib import Path
import sys
from hashlib import sha256
import json
import numpy as np
from PIL import Image
from rua_perception.observation import Identity, Observation
from rua_r06m.probability_regions import ProbabilityRegions
from old import ProbabilityRegions as LegacyRegions

errors = defaultdict(list)
mismatches = []

def compare(a, b, key):
    if type(a) != type(b):
        raise ValueError(key, type(a), type(b))
    if isinstance(a, dict):
        assert a.keys() == b.keys()
        for k in a:
            compare(a[k], b[k], key+'.'+k)
    elif isinstance(a, list):
        assert len(a) == len(b)
        for x,y in zip(a,b):
            compare(x,y,key+'[]')
    elif a != b:
        if type(a) != float:
            raise ValueError(key,a,b)
        errors[key].append(abs(a-b))

def record(actual, row):
    if actual != row['geometry']:
        mismatches.append(row['output'])
    compare(actual,row['geometry'],'geometry')


def rebuild(cls, obs, saved, row):
    regions = cls(obs, saved['probability'], row['query'], row['result']['backend'])
    np.testing.assert_array_equal(regions.labels, saved['labels'])
    assert regions.page() == row['result']
    geometries = []
    for item in regions.page()['regions']:
        rid = item['region_id']
        try:
            g = regions.geometry(rid)
        except ValueError as exc:
            g = dict(error=str(exc))
        geometries.append(dict(region_id=rid, result=g))
    return geometries


def review(root):
    # Reuse the Monitor verifier's construction, but compare both revisions
    # independently of the unmodified verifier's first exact failure.
    for name in ('inputs.sha256', 'outputs.sha256'):
        for line in (root / name).read_text().splitlines():
            checksum, path = line.split(None, 1)
            assert sha256((root / path).read_bytes()).hexdigest() == checksum
    rows = json.loads((root/'outputs/result.json').read_bytes())['source']
    events = {r['revision']: r for r in map(json.loads, (root/'inputs/stream.jsonl').read_bytes().splitlines())}
    for row in rows:
        rev = row['revision']
        event = events[rev]
        frame = root/'inputs/stream'/event['file']
        assert event['evidence'] == 'sha256:' + sha256(frame.read_bytes()).hexdigest()
        with np.load(frame, allow_pickle=False) as f:
            body = json.loads(str(f['body']))
            sid = body['state_id']
            assert row['camera'] == event['camera'] and row['time_s'] == body['time_s']
            assert int(f['capture_ns']) == event['captured_ns']
            identity = Identity(sid, sid, event['camera'], body['time_s'], event['frame'], event['source'])
            obs = Observation(identity, f['rgb'], f['z'], f['K'], f['T'], body)
            with Image.open(root/'outputs'/f"{rev}-{event['camera']}.png") as png:
                np.testing.assert_array_equal(obs.rgb, np.asarray(png))
        output = root/'outputs'/row['output']
        assert sha256(output.read_bytes()).hexdigest() == row['output_sha256']
        with np.load(output, allow_pickle=False) as saved:
            current = rebuild(ProbabilityRegions, obs, saved, row)
            assert current == rebuild(LegacyRegions, obs, saved, row)
            record(current, row)
    print('old == fixed',len(rows),'unequal to archive',mismatches)
    for key, d in sorted(errors.items()):
        print(key, len(d), max(d))


if __name__ == '__main__':
    review(Path(sys.argv[1]))
