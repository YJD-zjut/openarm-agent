"""Frozen-scene diagnostic only. Original observation and oracle never mixed in prediction."""
import json
import sys
from pathlib import Path
from hashlib import sha256
import numpy as np
from scipy.spatial.transform import Rotation
from r01_shadow import Static
from r03_plan import predict
from rua_r05.signal_history import check, one
from rua_r05.placement_windows import verify_boxes


def audit(root):
    ledger = one(root.glob('?'*32+'.jsonl'))
    events = list(map(json.loads,ledger.read_bytes().splitlines()))
    check(one(e for e in events if e['kind']=='r05_config')['tag']=='R05S017','source')
    refs = {r['ref']:r for e in events if e['kind']=='receipt'
            for r in [e['result']] if 'prediction' in r and 'ref' in r}
    snap = one(e for e in events if e['kind']=='sample' and e['snapshot_id']==refs['p4']['snapshot'])
    npz = root/f"{snap['source_index']}.npz"
    with np.load(npz,allow_pickle=False) as data:
        packet = dict(data)
    xml = root/'actual.xml'
    verify_boxes(xml,'R04G')
    sim = Static(xml)
    trace = root/'evaluation/trace.jsonl'
    state = one(r for r in map(json.loads,trace.read_bytes().splitlines()) if r['step']==47)['state']
    qpos = np.array(state[1:1+sim.m.nq])
    np.testing.assert_allclose(qpos[:7],packet['arm_q'],rtol=0,atol=1e-9)
    check(abs(state[0]-packet['time'])<1e-9,'time')
    measured = Static(xml)
    measured.reset(qpos)
    jaw_difference = (packet['jaw']-qpos[7:9]).tolist()
    qpos[7:9] = packet['jaw']
    sim.reset(qpos)
    check(not sim.hits(qpos[:7]),'initial collision')
    cases = []
    for key in ('p2','p3','p4'):
        ref = refs[key]
        check(ref['snapshot']==snap['snapshot_id'] and ref['state']==snap['state']['id'],'source binding')
        for yaw in (0,-45,45,-90,90):
            goal = dict(xyz=ref['prediction']['target']['xyz'],
                        quat=Rotation.from_euler('ZX',[yaw,180],degrees=True).as_quat().tolist())
            result = predict(xml,packet,packet['arm_q'],goal,locate=True,inspect_gap=True)
            if not yaw:
                for field in ('target','peak','end','samples','expected'):
                    check(result[field]==ref['prediction'][field],field)
            path = result.pop('joints')
            hits = []
            for i, q in enumerate(path):
                pairs = sim.hits(np.asarray(q))
                check(pairs==measured.hits(np.asarray(q)), 'jaw provenance changes contact')
                if pairs:
                    hits.append(dict(index=i,pairs=pairs,tcp=sim.fk(np.asarray(q))[0].tolist()))
            cases.append(dict(ref=key,yaw_deg=yaw,visible=result,oracle_hits=hits))
    return dict(packet_minus_trace_jaw_m=jaw_difference,hashes={str(f.relative_to(root)):sha256(f.read_bytes()).hexdigest()
                        for f in (ledger,trace,xml,npz)},cases=cases)


if __name__=='__main__':
    print(json.dumps(audit(Path(sys.argv[1])),indent=2,allow_nan=False))
