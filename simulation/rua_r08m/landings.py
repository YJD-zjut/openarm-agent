"""Contact comparison over independent fresh controls. No model or new steps."""
from collections import Counter
from pathlib import Path
import gzip
import hashlib
import io
import json
import os
import sys
import tarfile
import numpy as np

from .effects import read,solve,brief

OUT=Path(os.environ['R04_OUTPUT'])


def signature(b):
    return hashlib.sha256(b).hexdigest()


def normalize(r):
    return json.dumps(r,sort_keys=True,allow_nan=False,separators=(',',':')).encode()


def scan(fixture,store,put):
    reg=read(fixture/'registration.json')
    job=fixture.parent
    run=store/reg['run']
    src=read(job/'request')['source']
    assert reg['policy_inference'] is False and reg['cfg']==read(run/'config.json')
    assert not list(run.glob('*.response.json'))
    files={}
    for p in sorted(run.rglob('*')):
        if not p.is_file():
            continue
        b=p.read_bytes()
        name=p.relative_to(run).as_posix()
        files[name]=[len(b),signature(b)]
        if name in ('physics.npz','operations.json','stages.json','config.json','candidates.json','collision.json'):
            put(run.name+'/'+name,b)
    for p in sorted(fixture.glob('*.json')):
        put(run.name+'/study/'+p.name,p.read_bytes())
    e=read(fixture/'effects.json')
    ops=read(run/'operations.json')
    assert all(r['id']==o['attempt_id'] for r,o in zip(e['operations'],ops,strict=True))
    g=solve(run)
    rows=g['block0']
    stages=read(run/'stages.json')
    if ops:
        rows=[r for r in rows if r['t']>=ops[0]['actual_before']['sim_time']-1.e-8]
        assert brief(rows)==e['objects']['block0']
    last=ops[-1] if ops else None
    meta=dict(job=job.name,exit=int((job/'exit').read_text().split()[-1]),source=src,run=run.name,
              schema=reg['schema'],goal=reg['xy'],files=files,n=len(g['block0']),
              result=(last['reason'] if last and last.get('reason') else
                      'no_write' if not last else last['status']),
              partial=last and last['partial'],locked=last and last['halted'],
              stages=[r['label'] for r in stages],other_peak_mm=e['objects']['block1']['peak_xyz_shift_mm'],
              stages_time={r['label']:r['initial_time'] for r in stages})
    lower=next((s for s in stages if s['label']=='lower'),None)
    sub=next((s for s in e['stages'] if s['label']=='lower'),None)
    if sub:
        first=sub['block0']['first_support']['t']
        last_t=sub['block0']['end']['t']
        window=[r for r in rows if first<=r['t']<=last_t]
        assert all(v['pad_pairs']>=2 for v in window)
        meta.update(first_t=first,requested=lower['q_goal'],clock=lower.get('support_reference'),
                    contact_samples=sum(bool(r['table']) for r in window),
                    supported_transitions=[(r['t'],bool(r['table'])) for i,r in enumerate(window)
                        if not i or bool(window[i-1]['table'])!=bool(r['table'])],
                    lowest_gap_mm=min(v['min_gap_mm'] for v in window if v['table']),
                    peak_table_N=max(v['table_z_N'] for v in window),
                    final_table_N=window[-1]['table_z_N'],final_hand_N=window[-1]['hand_z_N'])
    raw=[]; before=hashlib.sha256()
    with gzip.open(run/'solve.jsonl.gz') as f:
        for b in f:
            x=json.loads(b)
            if x['target']!='block0':
                continue
            if not sub or x['solve_s']<first-1e-8:
                before.update(normalize({k:v for k,v in x.items() if k!='run'}))
            if (sub and first-.01<x['solve_s']<=last_t+.02 or
                round(1000*x['solve_s'])%50==0 or x['solve_s']>rows[-1]['t']-.025):
                raw.append(b)
    put(run.name+'/selected-block0.jsonl',b''.join(raw))
    meta.update(prefix_sha=before.hexdigest(),n_selected=len(raw))
    if ops:
        meta['outcome']={k:v for k,v in e['objects']['block0'].items() if k not in ('end','first_hand_and_table')}
    return meta


def main(jobs):
    results={}
    with tarfile.open(OUT/'min.tar.xz','x:xz',preset=2) as t:
        def put(name,b):
            info=tarfile.TarInfo(name)
            info.size=len(b)
            t.addfile(info,io.BytesIO(b))
        for job in jobs:
            for p in sorted(job.glob('*/registration.json')):
                r=scan(p.parent,Path('runs'),put)
                results[p.parent.name]=r
    group=[r for k,r in results.items() if k.startswith('shift-')]
    assert len(group)==3
    for key in ('schema','first_t','prefix_sha','requested','goal'):
        assert len({normalize(g[key]) for g in group})==1,key
    short=[r for k,r in results.items() if k.startswith('short-')]
    assert len(short)==2 and short[0]['prefix_sha']==short[1]['prefix_sha']
    print([(k,r['result']) for k,r in results.items()])
    (OUT/'evidence.json').write_text(json.dumps(results,indent=2,allow_nan=False))
    (OUT/'runs.txt').write_text(''.join(r['run']+'/\n' for r in results.values()))
    with (OUT/'original.sha256').open('w') as f:
        for r in results.values():
            for name,(_,sha) in r['files'].items():
                print(sha,' '+r['run']+'/'+name,file=f)


if __name__=='__main__':
    main(list(map(Path,sys.argv[1:])))
