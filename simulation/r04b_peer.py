"""Offline independent read of RB08 summaries and RB09 compact evidence, no sim loads."""
import sys,tarfile,hashlib,json,io,math
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation

def audit(path):
    blobs={}
    sha=lambda b:hashlib.sha256(b).hexdigest()
    index={k:(h,int(n)) for h,n,k in [x.split('\t') for x in (path/'index.tsv').read_text().splitlines()]}
    with tarfile.open(path/'evidence.tar.xz') as tar:
        for f in tar:
            assert f.isfile() and f.name not in blobs
            raw=tar.extractfile(f).read()
            assert index[f.name]==(sha(raw),len(raw))
            blobs[f.name]=raw
    print('RB09',sha((path/'evidence.tar.xz').read_bytes()),len(blobs),'of',len(index))
    assert len(blobs)==184
    table=json.loads(Path('../config/scene/measured_20261130.json').read_text())['protected']['front_table']['value']
    z=Rotation.from_quat(list(table['pose']['orientation'].values())).as_matrix()[:,2]
    for label in [f'RB0{n}{l}' for n in (5,7) for l in 'ABCD']:
        r=json.loads((path/(label+'.json')).read_bytes())
        key='runs/'+r['run']+'/'
        get=lambda name:json.loads(blobs[key+name+'.json'])
        mark='block1' if label in ['RB05A','RB05B'] else 'block0'
        raw=blobs[key+'physics.npz']
        a=np.load(io.BytesIO(raw),allow_pickle=False)
        q,t=a['qpos'],a['time']
        pairs=get('contacts')
        assert len(q)==len(t)==len(pairs) and np.all(np.diff(t)>0)
        layout=get('layout')
        ob=get('config')['objects']
        assert ob[int(mark[-1])][3]=='yellow'
        def xyz(k):return q[:,layout[k]:layout[k]+3]
        pos=xyz(mark)
        neighbor=xyz('block'+str(1-int(mark[-1])))
        change=pos[:,2]-pos[40,2]
        drift=max(np.linalg.norm(neighbor-neighbor[40],axis=1))
        def both(rows):
            contacts={y if x==mark else x for x,y in rows if mark in (x,y)}
            return 'front_table' not in contacts and all('openarm_right_'+side+'_finger_collision' in contacts for side in ('left','right'))
        contact=[both(x) for x in pairs]
        valid=[bool(f and z>.05) for f,z in zip(contact,change,strict=True)]
        assert sum(valid[-100:])==r['target']['bilateral_off_table_last_100'],(label,sum(valid[-100:]),r['target']['bilateral_off_table_last_100'],pairs[-1])
        assert abs(change[-1]-r['target']['lift_m'])<1e-10 and abs(drift-r['neighbor']['excursion_m'])<1e-10
        calls=get('developer')['calls']
        ops=get('operations')
        assert [o['status'] for o in ops]==r['actions']
        stages=get('stages')
        assert max((s['peak_joint_tracking_rad'] for s in stages),default=None)==r['max_joint_tracking_rad']
        row=dict(run=r['run'],seconds=t[-1],steps=len(t),last100_contact_only=sum(contact[-100:]),last100=sum(valid[-100:]),lift_mm=1000*change[-1],
                 drift_mm=1000*drift,actions=r['actions'])
        if label.startswith('RB05'):
            a=calls[1]['result']['options'][0]
            assert a==r['option'] and ops[0].get('reason')==r['stop']
            row.update(extra=a['extra_inspection_move'],predicted=a['projected_border_px'],reason=r['stop'])
        else:
            flags=[c['result']['solution_found'] for c in calls if c['tool']=='plan_center']
            assert flags==r['ik']
            row.update(ik=flags)
            if stages:
                tcp=np.array(stages[1]['actual_tcp'])
                d=tcp[:3,3]-np.array(stages[1]['initial_tcp'])[:3,3]
                for k,v in [('angle_deg',tcp[:3,2]),('travel_deg',d)]:
                    row[k]=math.degrees(math.acos(-v@z/np.linalg.norm(v)))
                    assert abs(r[k]-row[k])<1e-6
        print(label,json.dumps(row))
if __name__=='__main__':
    if not __debug__:raise RuntimeError()
    audit(Path(sys.argv[1]))
