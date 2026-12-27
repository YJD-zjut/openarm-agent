"""Researcher-only audit. Uses logged policy queries, never feeds the agent."""
from pathlib import Path
import hashlib,json,time,sys
import numpy as np
from rua_r07c.region import visible


def replay(folder):
    root=Path('runs')/json.loads((folder/'session_cost.json').read_text())['run']
    events=list(map(json.loads,next(root.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
    for read in json.loads((folder/'measure.json').read_text())['reads']:
        q=read['query']
        e,=[e for e in events if e['kind']=='sample' and e['snapshot_id']==q['snapshot_id']]
        with np.load(root/f"{e['source_index']}.npz") as d:
            assert all(hashlib.sha256(d[k].tobytes()).hexdigest()==v for k,v in e['hashes'].items())
            args=[d[q['camera']+k] for k in ('','_z','_K','_T')]+[q,json.loads(str(d['hand'])),read['world']]
        t=time.perf_counter()
        try:r=visible(*args)
        except ValueError as ex:r=dict(unknown=str(ex))
        ms=(time.perf_counter()-t)*1000
        row=dict(run=folder.name,q=q,turn=read['turn'],point=read['world'],region=r,ms=ms)
        truth=read.get('offline_only')
        if truth:
            row.update(outside_mm=1000*max(truth['abs_minus_half_m']),
                       point_minus_top_mm=1000*(read['world'][2]-truth['top_z_m']))
            if r.get('inner_world_min_max_m'):row['inner_minus_top_mm']=1000*(r['inner_world_min_max_m'][1][2]-truth['top_z_m'])
            if 'unknown' not in r:row.update(max_minus_top_mm=1000*(r['world_xyz_max_m'][2]-truth['top_z_m']))
        yield row


if __name__=='__main__':
    for folder in sys.argv[1:]:
        for row in replay(Path(folder)):print(json.dumps(row,allow_nan=False))
