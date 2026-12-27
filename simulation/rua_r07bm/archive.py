"""A non-interventional head-to-head test on existing native exposures."""
from dataclasses import asdict
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path

import numpy as np
from rua_perception.observation import Observation, Identity
from rua_r06m.clip_local_service import Resident
from rua_r06m.openarm_feed import OpenArmFeed
from rua_r07m.panda import read_subset
from .changes import Timeline, contrast
from .specialist import measure, check_rays

OUT = Path(os.environ['R04_OUTPUT'])
ARCHIVE = ('e581c1de4d2b40d7918bb0a3cf98d456', 'ad1ed6920eaf4bc1b9ab6318df8f7dc5',
           '3b3cd5d6ffa843758cab1934c621b52f', '481783c1a7c54e54b588689539ee0fbf')


def openarm(root, client):
    lines = (root/'stream.jsonl').read_bytes()
    events = list(map(json.loads, lines.splitlines()))
    ref, = set(e['reference'] for e in events)
    cameras = tuple(dict.fromkeys(e['camera'] for e in events))
    sources = []
    def emit(kind, **kw):
        if kind == 'queued':
            sources.append(kw['source'])
    feed = OpenArmFeed(root, ref, cameras, emit)
    feed.poll()
    feed.finish_publications()
    # Delayed first pull through *the original Inbox*. No live timing claim.
    last = feed.box.take()
    assert last['source'] == sources[-1]
    feed.box.finish(last['seq'], 'offline')
    cameras_out = {}
    for camera in cameras:
        index = Timeline((root.name, ref), camera)
        by_rev = {}
        for src in sources:
            present = camera in src['views']
            obs = feed.observation(src, camera) if present else None
            row = index.add(src, obs)
            if present:
                by_rev[row.camera_revision] = src
        summary = index.summary()
        summary.update(rows=list(map(asdict, index.rows)), latest=max(by_rev))
        cameras_out[camera] = summary
        print(root.name, camera, summary['samples'], summary['sampled_edges'],
              'peak', summary['peak_revision'], index.peak.time_s, flush=True)
        if camera != 'd415':
            continue
        latest = feed.observation(by_rev[max(by_rev)], camera)
        for key, rev in [('latest_result', max(by_rev)), ('peak_result', index.peak.camera_revision)]:
            obs = feed.observation(by_rev[rev], camera)
            result, seg = measure(obs, 'red block', client.predict)
            result['comparison'] = check_rays(seg, index.initial, latest)
            summary[key] = result
            print(key, rev, result['peak_response'], len(result['regions']),
                  [r['median_rgb'] for r in result['regions'][:3]], flush=True)
    return dict(manifest=sha256(lines).hexdigest(), run=root.name, profile='playback',
                cameras=cameras_out)


def panda(client):
    root = Path(os.environ['OPENARM_SIM_ROOT'])/'R05M-sources'/'R07S002'
    run, data, meta = read_subset(root)
    results = {}
    first = None
    for i in (70, 75):
        raw = data[f'{run}/r05-frame-{i}.npz']
        h = sha256(raw).hexdigest()
        with np.load(BytesIO(raw), allow_pickle=False) as z:
            assert int(z['step']) == i
            c = 'agentview'
            sid = f'{run}/{i}/{h}'
            ident = Identity(sid, sid, c, float(z['time']), 'world', 'archived Panda RGB-D')
            obs = Observation(ident, z[c], z[c+'_z'], z[c+'_K'], z[c+'_T'],
                              dict(state_id=sid, time_s=ident.time_s))
        first = first or obs
        results[i] = dict(source=h, contrast=contrast(first, obs)[0])
        for query in ('red cube','blue cube'):
            r, _ = measure(obs, query, client.predict)
            results[i][query] = r
            print('Panda', i, query, r['peak_response'], [x['median_rgb'] for x in r['regions'][:3]], flush=True)
    return dict(archive=meta['subset_sha256'], results=results)


def main():
    with Resident(OUT/'service', OUT.name, 'cuda') as client:
        (OUT/'panda.json').write_text(json.dumps(panda(client), allow_nan=False))
        for run in ARCHIVE + ('a9886cb44e8a4f949b40971cf7ff0376',):
            path = (Path.cwd() if run not in ARCHIVE else Path.home()/'evorua-r04-monitor'/'simulation')/'runs'/run
            result = openarm(path, client)
            (OUT/(run+'.json')).write_text(json.dumps(result, allow_nan=False))


if __name__ == '__main__':
    main()
