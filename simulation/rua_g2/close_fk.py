"""Independent FK of recorded states only. No time integration."""
import gzip,os,json,hashlib
from pathlib import Path
import numpy as np
import mujoco as mj
if not __debug__:raise RuntimeError
src=Path('r03c_data')
base=Path(os.environ['EVORUA_RAW_ROOT'])
get=lambda f:json.loads(f.read_bytes())
sha=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
manifest=get(src/'G2-close-assets/manifest.json')
print('MuJoCo',mj.__version__,'assets',len(manifest['assets']))
for tag,meta in manifest['cases'].items():
    root=base/'runs'/meta['run'];d=src/tag;book=get(d/'files.json')
    assert sha(root/'actual.source.xml')==book['actual.xml'] and sha(root/'0.npz')==book['0.npz']
    m=mj.MjModel.from_xml_path(str(root/'actual.xml'));v=mj.MjData(m)
    sid=m.site('gripper0_grip_site').id
    assert m.geom_bodyid[6]==1
    v.qpos[:9]=np.r_[np.load(root/'0.npz')['arm_q'],np.load(root/'0.npz')['jaw']]
    mj.mj_forward(m,v)
    initial=v.site_xpos[sid].copy()
    sample=next(e['state'] for e in map(json.loads,next(d.glob('?'*32+'.jsonl')).open()) if e['kind']=='sample')
    print(tag,'packet FK vs observation m',float(np.linalg.norm(initial-sample['eef'])))
    site=m.site_bodyid[sid];r=np.linalg.norm(m.site_pos[sid])
    while site!=m.body('robot0_base').id:
        assert site>0
        r+=np.linalg.norm(m.body_pos[site])
        for j in np.where(m.jnt_bodyid==site)[0]:
            assert m.jnt_type[j]==mj.mjtJoint.mjJNT_HINGE
            r+=2*np.linalg.norm(m.jnt_pos[j])
        site=m.body_parentid[site]
    upper=v.xpos[site,2]+r
    if 'workspace_upper_z' in sample:assert abs(upper-sample['workspace_upper_z'])<1e-10
    trace=list(map(json.loads,(d/'evaluation/trace.jsonl').open()))
    scan=list(map(json.loads,gzip.open(d/'a11.jsonl.gz')))
    end={e['end']:e for e in map(json.loads,(d/'control/audit.jsonl').open())}
    eef={round(x['time']*20):x['tcp'] for x in scan if x['terminal']}
    errors=[];poses=[]
    for t in trace:
        s=t['state'];v.qpos[:]=s[1:1+m.nq];mj.mj_forward(m,v)
        xyz=v.site_xpos[sid].copy();poses.append(xyz)
        if t['step'] in end:errors.append(float(np.linalg.norm(eef[t['step']]-xyz)))
    print(tag,len(trace),'upper',float(upper),'max terminal FK error m',max(errors),'end',xyz.tolist(),'z range',np.min(poses,axis=0)[2],np.max(poses,axis=0)[2])
    print('end errors m',errors)
