"""Developer replay: compare a selected static ray set with the original one-shot.
No controls, automatic policy decisions, ground-truth masks or new exposures.
"""
from hashlib import sha256
import json
from pathlib import Path
import sys
import numpy as np

from rua_r04b.anchor import compare
from .clip_local_service import Resident
from .history_join import OUT
from .motion_review import save
from .openarm_feed import OpenArmFeed
from .probability_regions import segment_observation


def reference(obs, predictor):
    regions = segment_observation(obs, 'blue cube', predictor=predictor)
    valid = (regions.labels != 0) & obs.view.valid
    if not valid.any():
        raise ValueError('no depth-backed response')
    v = np.argwhere(valid)
    y, x = v[np.argmin(np.sum((v - np.median(v, axis=0))**2, axis=1))]
    return valid, [int(x), int(y)], regions


def rayset(seed, obs, mask, pixel):
    if (seed.identity.camera != obs.identity.camera or seed.identity.source != obs.identity.source
            or not np.array_equal(seed.K, obs.K) or seed.rgb.shape != obs.rgb.shape
            or not np.array_equal(seed.view.source['T_base_camera'], obs.view.source['T_base_camera'])):
        raise ValueError('different camera rays')
    patch = obs.rgb[mask].astype(float)
    joint = mask & obs.view.valid
    dz = obs.view.depth[joint] - seed.view.depth[joint]
    change = np.abs(patch - seed.rgb[mask])
    return dict(rgb=np.median(patch, axis=0).tolist(),
                mad_rgb=np.median(change, axis=0).tolist(),
                signed_rb_p50=float(np.median(patch[:,0]-patch[:,2])),
                depth_samples=len(dz), dz_m=np.percentile(dz, [10,50,90]).tolist() if len(dz) else None,
                point=compare(seed, obs, pixel), identity=None, authorization=None)


def replay(root, start, end, predictor):
    feed = OpenArmFeed(root, start['reference'], start['views'], lambda *a, **k: None)
    samples = []
    for event in map(json.loads, (root/'stream.jsonl').read_bytes().splitlines()):
        if event['published_ns'] > end['returned_ns']:
            break
        feed.add(event)
        r = event['revision']
        _, obs = feed._verified(r)
        if not samples:
            assert r == 1 and event['published_ns'] <= start['start_ns']
            seed = obs
            mask, pixel, regions = reference(seed, predictor)
        elif obs.body['operation_count'] != start['operation']:
            raise ValueError('different operation')
        samples.append(dict(revision=r, t=event['time_s'], evidence=event['evidence'],
                            captured_ns=event['captured_ns'], published_ns=event['published_ns'],
                            **rayset(seed, obs, mask, pixel)))
    assert samples[-1]['t'] == end['returned_s']
    old = next(s for s in samples if s['t'] >= start['start_s'] + start['request']['after_s'])
    return dict(run=root.name, samples=samples, pixel=pixel, count=int(mask.sum()),
                components=regions.count, request=regions.metadata['client_request_id'],
                binding=regions.source_binding, region_query=regions.identity, original_rev=old['revision'])


def score(record, activity):
    # Relative colour is ONLY a detector under test, not an execution gate.
    events = {e['sim_s']:e['geom'] for e in activity if e['kind']=='render_only'}
    samples = record['samples']
    def positive(row):
        return row['signed_rb_p50'] > 0
    def truth(row):
        return events.get(row['t']) == 'block0'
    def times(mode):
        return [s['t'] for s in samples if mode(s)]
    return dict(truth=times(truth), red=times(positive),
                false_alarm=times(lambda s:positive(s) and not truth(s)),
                missed=times(lambda s:truth(s) and not positive(s)),
                first=positive(samples[record['original_rev']-1]), last=positive(samples[-1]),
                renders=list(events.items()))


if __name__ == '__main__':
    inventory = json.loads(Path(sys.argv[1]).read_bytes())
    cases = []
    with Resident(OUT/'professional-service', OUT.name, 'cpu', int(sys.argv[2])) as clip:
        for i in range(1,6):
            job = OUT.parent/('M05-R06REV'+str(i))
            root = Path('runs')/(job/'run').read_text().strip()
            folder, = (root/'motion-reviews').iterdir()
            inputs = [root/'stream.jsonl', root/'activity.jsonl', folder/'start.json', folder/'return.json']
            for f in inputs:
                b = f.read_bytes()
                assert [len(b), sha256(b).hexdigest()] == inventory[str(f)], f
            record = replay(root, *[json.loads(f.read_bytes()) for f in inputs[2:]], clip.predict)
            save(OUT/('trace%d.json'%i), record)
            stats = score(record, map(json.loads, inputs[1].read_bytes().splitlines()))
            cases.append(dict(case=i, run=root.name, frames=len(record['samples']), **stats))
            print(i, len(stats['truth']), len(stats['red']), stats['false_alarm'], stats['missed'], flush=True)
    save(OUT/'result.json', dict(cases=cases, developer=True, workflow='posthoc frozen playback'))
