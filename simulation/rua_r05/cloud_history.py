"""Offline same-path cloud substitution. No change to the runtime or collision guard."""
import json
import sys
from pathlib import Path
from hashlib import sha256
from unittest.mock import patch
import numpy as np
import r03_plan as plan
from rua_r05.signal_history import check,one


def audit(root):
    ref=json.loads((Path(__file__).parent/'results/D092/static.json').read_bytes())
    for name,digest in ref['hashes'].items():
        check(sha256((root/name).read_bytes()).hexdigest()==digest,name)
    ledger=one(root.glob('?'*32+'.jsonl'))
    snaps=[e for e in map(json.loads,ledger.read_bytes().splitlines()) if e['kind']=='sample']
    check([e['source_index'] for e in snaps]==[1,3],'samples')
    xml=root/'actual.xml'
    packets=[]
    clouds=[]
    for e in snaps:
        with np.load(root/f"{e['source_index']}.npz",allow_pickle=False) as data:
            p=dict(data)
        for key,digest in e['hashes'].items():
            check(sha256(p[key].tobytes()).hexdigest()==digest,key)
        s=plan.Static(xml)
        q=s.d.qpos.copy()
        q[:9]=np.r_[p['arm_q'],p['jaw']]
        s.reset(q)
        clouds.append(plan.visible_clouds(s,p))
        packets.append(p)
    current=packets[-1]
    rows=[]
    for c in ref['cases']:
        runs=[]
        for cloud in clouds:
            with patch.object(plan,'visible_clouds',return_value=cloud):
                runs.append(plan.predict(xml,current,current['arm_q'],c['visible']['target'],locate=True))
        old,new=runs
        check(old['joints']==new['joints'],'changed path')
        for k in ('peak','end','samples','expected','overlap_location'):
            check(new[k]==c['visible'][k],k)
        pairs=sorted({pair for item in c['oracle_hits'] for pair in item['pairs']})
        by_camera = {}
        if old['peak']['palm'] and not new['peak']['palm']:
            for age,cloud in zip(('old','now'),clouds):
                for camera,points in cloud.items():
                    with patch.object(plan,'visible_clouds',return_value={camera:points}):
                        part=plan.predict(xml,current,current['arm_q'],c['visible']['target'],locate=True)
                    check(part['joints']==new['joints'],'changed camera path')
                    by_camera[age+'_'+camera]=dict(peak=part['peak'],spans=part['overlap_location']['palm'])
        rows.append(dict(camera_followup=by_camera,ref=c['ref'],yaw=c['yaw_deg'],old=old['peak'],now=new['peak'],
                         old_spans=old['overlap_location']['palm'],pairs=pairs,
                         basket_palm=any(p.endswith((':88/66',':89/66')) for p in pairs)))
    return dict(snapshots=[e['snapshot_id'] for e in snaps],cases=rows)


if __name__=='__main__':
    print(json.dumps(audit(Path(sys.argv[1])),indent=2))
