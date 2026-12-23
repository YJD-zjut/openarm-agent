"""D112 offline. Compare simultaneous turn/descent with a turn at current TCP first."""
import json,sys
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from r01_shadow import Static,samples
from r03_plan import predict
from rua_r05.signal_history import check,one
from rua_r05.prior_depth import compare
from rua_r05.closure_shadow import first_touch


def audit(root):
    events=list(map(json.loads,one(root.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
    check(one(e for e in events if e['kind']=='r05_config')['tag']=='R05S019','source')
    snaps=[e for e in events if e['kind']=='sample']
    check(len(snaps)==3 and snaps[0]['hashes']==snaps[1]['hashes'],'initial repeat')
    snaps=snaps[1:]
    check([e['state']['steps'] for e in snaps]==[10,47],'captures')
    xml=root/'actual.xml'
    sim=Static(xml)
    with np.load(root/f"{snaps[0]['source_index']}.npz") as f: prior=dict(f)
    with np.load(root/f"{snaps[1]['source_index']}.npz") as f: packet=dict(f)
    state=one(x for x in map(json.loads,(root/'evaluation/trace.jsonl').read_bytes().splitlines()) if x['step']==47)['state']
    q=np.array(state[1:1+sim.m.nq])
    rows=[]
    for key in ('p2','p15'):
        rec=one(e['record'] for e in events if e['kind']=='workspace_plan' and e['record']['ref']==key)
        check(rec['snapshot']==snaps[1]['snapshot_id'],'capture')
        check(rec['prediction']['prior_depth']['snapshot']==snaps[0]['snapshot_id'],'source')
        for turn_first in (False,True):
            goal=dict(xyz=rec['prediction']['target']['xyz'],
                      quat=Rotation.from_euler('ZX',[-45,180],degrees=True).as_quat().tolist())
            pred=predict(xml,packet,packet['arm_q'],goal,inspect_gap=True,
                        via=packet['eef'].tolist() if turn_first else None)
            path=np.array(pred.pop('joints'))
            sim.reset(q)
            coarse=sum(bool(sim.hits(j)) for j in path)
            dense=np.asarray(list(samples(path,.003)))
            hits=sim.inspect(path)
            hits.pop('nodes')
            check(len(dense)==hits['n'],'density')
            touch=None
            if pred['end'] and not hits['hit_samples']:
                touch=first_touch(sim,q,path[-1])
            sim.reset(q)
            rows.append(dict(ref=key,turn_first=turn_first,visible=pred,
                 visible_dense=compare(xml,packet,packet,dense)['peak'],
                 prior_dense=compare(xml,prior,packet,dense)['peak'],
                 static=hits,coarse_hit_samples=coarse,end_hits=sim.hits(path[-1]),closure=touch))
    return rows

if __name__=='__main__':
    print(json.dumps(audit(Path(sys.argv[1])),indent=2))
