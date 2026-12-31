"""Check paired simulation controls and expose timing independently of the reader."""
import json
import os
from pathlib import Path
import sys
import tarfile
import numpy as np
from .effects import read
from .landings import signature
from .change_controls import load_bundle
from .visible_change import compare,compact

OUT=Path(os.environ['R04_OUTPUT'])


def check(d,archive):
    reg=read(d/'registration.json')
    run=Path('runs')/reg['run']
    assert not reg['policy_inference'] and reg['cfg']==read(run/'config.json')
    calls=read(d/'calls.json')['calls']
    a,z=ops=read(run/'operations.json')
    assert all(o['status']=='completed' and not o['halted'] for o in ops)
    assert all(c['reply']['attempt_id']==o['attempt_id'] for c,o in zip((calls[3],calls[5]),ops))
    result=dict(run=run.name,source=read(d.parent/'request')['source'],schema=reg['schema'],
                names=[c['tool'] for c in calls],cfg=reg['cfg'],ms=[round((c['end_ns']-c['start_ns'])*1e-6,3) for c in calls])
    result['sum_ms']=sum(result['ms'])
    result['objects']=read(d/'effects.json')['objects']
    with np.load(run/'physics.npz',allow_pickle=False) as p:
        result['trace']={k:signature(p[k].tobytes()) for k in p.files}
    result['contacts']=signature((run/'contacts.json').read_bytes())
    result['files']={}
    for file in sorted(run.rglob('*')):
        if file.is_file():
            rel=file.relative_to(run)
            result['files'][str(rel)]=[file.stat().st_size,signature(file.read_bytes())]
            if file.suffix in ('.json','.npz','.png') or (
                        file.suffix=='.npy' and d.name=='paired-Reader'):
                archive.add(file,arcname=run.name+'/'+str(rel))
    for file in d.glob('*.json'):
        archive.add(file,arcname=run.name+'/study/'+file.name)
    ids=[c['reply']['snapshot_id'] for c in calls if c['tool']=='get_robot_snapshot']
    assert ids[:2]==[a['observation_before'],z['observation_before']]
    ids.insert(1,a['alignment']['snapshot_id'])
    assert set(ids)=={p.name.split('.')[0] for p in run.glob('*.body.json')}
    frames={sid:load_bundle(run,sid) for sid in ids}
    result['exposures']=[dict(sim_s=x[0].ts,sha={f.camera:f.digest for f in x}) for x in frames.values()]
    pairs=[(3,0,1,'prior_to_closure_evidence'),(4,0,2,'prior_surface_evidence'),(6,2,3,'prior_surface_evidence')]
    result['readings']=[]
    if d.name=='paired-Predicted':
        assert all(k not in calls[i]['reply'] for i,_,_,k in pairs)
        return result
    trace=read(run/'read_pairs.json')
    for i,src,dst,k in pairs:
        expected=compare(frames[ids[src]],frames[ids[dst]])
        assert calls[i]['reply'][k].items()>=compact(expected).items()
        row,=[v for v in trace if v.get('data',{}).get('dest',{}).get('sid')==ids[dst]]
        for key in ['source','dest','regions']:
            assert row['data'][key]['sha']==expected[key]['sha'] if key!='regions' else row['data'][key]==expected[key]
        result['readings'].append(expected['regions'])
    row,=[v for v in trace if v['scope']=='alignment']
    stages={r['label']:r for r in trace if r['scope']=='native_stage'}
    data=row['data']
    c=calls[3]
    t0,t1,t2,t3,t4=(row['heard_ns'],row['pinned_ns'],data['start_ns'],data['ready_ns'],row['writer_return_ns'])
    assert c['start_ns']<=t0<=t1<=t2<=t3<=row['attached_ns']<=c['end_ns']
    assert row['attempt']==a['attempt_id']
    result['timing']=dict(mode=row['mode'],pin_ms=(t1-t0)/1e6,compute_ms=(t3-t2)/1e6,
                         return_minus_ready_ms=(t4-t3)/1e6,close_invocation_minus_ready_ms=(stages['close']['ns']-t3)/1e6,
                         actor_opportunity_s=row['at_return_s'],measurement_s=data['dest']['sim_s'])
    return result


def main(job):
    assert (job/'exit').read_text().split()[-1]=='0'
    with tarfile.open(OUT/'comparison.tar.xz','x:xz',preset=2) as tar:
        results=[check(job/('paired-'+k),tar) for k in ('Predicted','Reader','AfterReturn')]
    for r in results:
        differences=[k for k in ('cfg','schema','names','trace','contacts','objects') if r[k]!=results[0][k]]
        r['changes_vs_original']=differences
        print(r['run'][:8],r['sum_ms'],differences,r.get('timing'))
    (OUT/'comparison.json').write_text(json.dumps(results,allow_nan=False,indent=2))
    (OUT/'runs.txt').write_text(''.join(r['run']+'/\n' for r in results))
    with (OUT/'original.sha256').open('w') as f:
        for r in results:
            for name,(_,digest) in r['files'].items():
                print(digest,' '+r['run']+'/'+name,file=f)


if __name__=='__main__':
    main(Path(sys.argv[1]))
