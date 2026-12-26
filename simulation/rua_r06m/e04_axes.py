"""Validate archived BodyView signs against the original independent receipt matrices."""
from pathlib import Path
from hashlib import sha256
import json, os, sys
import numpy as np
from PIL import Image
from rua_perception.observation import Observation, Identity
from .probability_regions import ProbabilityRegions
from .body_view import local_surface

out=Path(os.environ['R04_OUTPUT'])
root=Path(sys.argv[1])
prior=out.parent/'M01-R06E04VIEW'
def read(path): return json.loads(path.read_bytes())
def digest(path): return sha256(path.read_bytes()).hexdigest()
index=read(prior/'result.json')
assert index['run']==root.name=='50196b19cf954b949147f46382f3b97b'
for name,value in index['sources'].items():
    assert digest(root/name)==value
cal=read(root/'camera_model.json')
ops=read(root/'operations.json')
records=[op[key] for op in ops for key in ('actual_before','actual_after')]
import mujoco as mj
from model import make
from plan import fk
stages=read(root/'stages.json')
m=make(read(root/'config.json'))
d=mj.MjData(m)
with np.load(root/'physics.npz',allow_pickle=False) as data:
    times=data['time']
    qpos=data['qpos']
frames=[]
mount={}
for row in index['rows']:
    sid,cam,t=row['sid'],row['camera'],row['t']
    body=read(root/(sid+'.body.json'))['measurement']
    packet=read(root/(sid+'.json'))['frames'][cam]
    assert packet['sim_time']==t and packet['revision']==sid+cam
    T=np.array(packet['T_base_optical'])
    c=cal[cam]
    intrinsic=np.array([[c['fx'],0,c['ppx']],[0,c['fy'],c['ppy']],[0,0,1.]])
    K=intrinsic.copy()
    K[:2,2]-=.5
    rgb=np.asarray(Image.open(root/(sid+cam+'.png')).convert('RGB'))
    depth=np.load(root/(sid+cam+'.npy'),allow_pickle=False)
    obs=Observation(Identity(sid,sid,cam,t,'base','OpenArm MuJoCo'),rgb,depth,K,T,body)
    a=prior/row['archive']
    assert digest(a)==row['sha256']
    page=row['regions']
    with np.load(a,allow_pickle=False) as data:
        r=ProbabilityRegions(obs,data['probability'],page['description'],page['backend'],threshold=page['threshold'])
        assert np.array_equal(r.labels,data['labels'])
    assert r.source_binding==page['binding'] and r.count==len(page['regions'])
    receipts=[np.asarray(v['tcp_pose']['T_base_tcp']) for v in records if v['run_id']==root.name and v['sim_time']==t]
    item=dict(sid=sid,cam=cam,t=t,receipts=len(receipts),regions=[])
    frames.append(item)
    segments=[np.array(v[key]) for v in stages for at,key in
              [('initial_time','initial_tcp'),('finished_time','actual_tcp')] if v.get(at)==t and key in v]
    item['stage_records']=len(segments)
    receipts+=segments
    if not receipts: continue
    F=receipts[0]
    joints=body['joints']
    addr=[int(m.jnt_qposadr[m.joint(n).id]) for n in joints['name']]
    d.qpos[addr]=joints['position']
    mj.mj_kinematics(m,d)
    item['body_fk_matrix_delta']=float(np.abs(fk(d)-F).max())
    samples=np.flatnonzero(times==t)
    item['exact_physics_samples']=len(samples)
    if len(samples)==1:
        item['joint_delta']=float(np.abs(qpos[samples[0],addr]-d.qpos[addr]).max())
        d.qpos[:]=qpos[samples[0]]
        mj.mj_kinematics(m,d)
        item['physics_fk_matrix_delta']=float(np.abs(fk(d)-F).max())
    item['same_clock_matrix_spread']=max(float(np.abs(f-F).max()) for f in receipts)
    extrinsic=T if cam=='d415' else np.linalg.solve(F,T)
    ref=mount.setdefault(cam,extrinsic)
    item['mount_translation_delta_m']=float(np.linalg.norm(extrinsic[:3,3]-ref[:3,3]))
    item['mount_rotation_matrix_delta']=float(np.abs(extrinsic[:3,:3]-ref[:3,:3]).max())
    for entry in page['regions']:
        region=entry['region_id']
        p=local_surface(r,region)
        y,x=np.where((r.labels==int(region.split(':')[-1])) & np.isfinite(depth) & (depth>0))
        rays=np.linalg.solve(intrinsic,np.vstack((x+.5,y+.5,np.ones(len(x)))))
        world=T@np.vstack((rays*depth[y,x],np.ones(len(x))))
        center=np.median(world,axis=1)
        signed=np.linalg.solve(F,center)[:3]
        item['regions'].append(dict(pixels=len(x),capture=p,
            axes_delta=float(np.max(np.abs(np.array(list(p['tcp_axes_in_base'].values())).T-F[:3,:3]))),
            local_delta_m=float(np.linalg.norm(signed-p['offset_from_capture_tcp_local_m'])),
            base_delta_m=float(np.linalg.norm(center[:3]-F[:3,3]-p['offset_from_capture_tcp_base_m']))))
assert len({(x['sid'],x['cam']) for x in frames})==14
(out/'result.json').write_text(json.dumps(dict(operations_sha256=digest(root/'operations.json'),
    sources={n:digest(root/n) for n in ('config.json','physics.npz','stages.json')},index_sha256=digest(prior/'result.json'),frames=frames),allow_nan=False))
print(len(frames),sum(len(f['regions']) for f in frames))
