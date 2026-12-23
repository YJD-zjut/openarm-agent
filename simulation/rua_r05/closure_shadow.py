"""Offline D111: frozen body/scene, sampled paths and first touch on symmetric closing.
No integration. Never a grasp classifier or planning source.
"""
import json,sys
from pathlib import Path
from hashlib import sha256
import numpy as np
from scipy.spatial.transform import Rotation
from r01_shadow import Static
from r03_plan import predict
from rua_r05.signal_history import one,check
from rua_r05.placement_windows import verify_boxes


def first_touch(sim,state,last):
    q=state.copy()
    check(np.allclose(sim.m.jnt_range[7:9],[[0,.04],[-.04,0]]),'unexpected gripper')
    q[:7]=last
    for i in range(81):
        q[7:9]=state[7:9]*(1-i/80)
        sim.reset(q)
        contacts=[]
        for c in sim.d.contact:
            a,b=map(int,sim.m.geom_bodyid[c.geom])
            if a in sim.robot or b in sim.robot:
                contacts.append(dict(geom=c.geom.tolist(),body=[a,b],distance=float(c.dist)))
        if contacts:
            return dict(index=i,jaw=q[7:9].tolist(),contacts=contacts)
    return None


def audit(root,plan):
    ledger=one(root.glob('?'*32+'.jsonl'))
    trace=root/'evaluation/trace.jsonl'
    xml=root/'actual.xml'
    events=list(map(json.loads,ledger.read_bytes().splitlines()))
    check(one(e for e in events if e['kind']=='r05_config')['tag']=='R05S019','source')
    verify_boxes(xml,'R04G')
    ref=one(e for e in events if e['kind']=='workspace_plan' and e['record']['ref']==plan)
    rec=ref['record']
    obs=one(e for e in events if e['kind']=='sample' and e['snapshot_id']==rec['snapshot'])
    check(obs['state']['id']==rec['state'] and obs['state']['steps']==47,'observation')
    npz=root/f"{obs['source_index']}.npz"
    with np.load(npz,allow_pickle=False) as f:
        packet=dict(f)
    for k,h in obs['hashes'].items():
        check(sha256(packet[k].tobytes()).hexdigest()==h,k)
    sim=Static(xml)
    state=one(x for x in map(json.loads,trace.read_bytes().splitlines()) if x['step']==47)['state']
    q=np.array(state[1:1+sim.m.nq])
    np.testing.assert_allclose(packet['arm_q'],q[:7],rtol=0,atol=1e-9)
    check(abs(packet['time']-state[0])<1e-9,'time')
    rows=[]
    for yaw in (0,-45,45,-90,90):
        goal=dict(xyz=rec['prediction']['target']['xyz'],
                  quat=Rotation.from_euler('ZX',[yaw,180],degrees=True).as_quat().tolist())
        pred=predict(xml,packet,packet['arm_q'],goal,inspect_gap=True,locate=True)
        path=np.array(pred.pop('joints'))
        if yaw==0:
            np.testing.assert_allclose(ref['joints'],path,atol=1e-9,rtol=0)
            for key in ('end','peak','samples','target'):
                check(pred[key]==rec['prediction'][key],key)
        sim.reset(q)
        hits=sim.inspect(path)
        hits.pop('nodes')
        touch=None
        if pred['end'] and not hits['hit_samples']:
            touch=first_touch(sim,q,path[-1])
        rows.append(dict(yaw=yaw,visible=pred,static=hits,closure=touch))
    return dict(run=root.name,source=rec['ref'],hashes={str(p.relative_to(root)):sha256(p.read_bytes()).hexdigest()
        for p in (xml,trace,ledger,npz)},rows=rows)


if __name__=='__main__':
    print(json.dumps([audit(Path(sys.argv[1]),plan) for plan in ('p2','p15')],indent=2,allow_nan=False))
