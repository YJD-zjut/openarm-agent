"""Static previously observed D415 image. No model, labels or physics."""
from pathlib import Path
import sys
import numpy as np
from PIL import Image
from model import read
from rua_perception.observation import Observation,Identity

p=Path(sys.argv[1])
sid=read(p/'developer.json')['observations'][0]['snapshot_id']
f=read(p/(sid+'.json'))['frames']['d415']
c=f['components']
k=c['intrinsics']
K=np.array([[k['fx'],0,k['ppx']-.5],[0,k['fy'],k['ppy']-.5],[0,0,1.]])
im=np.asarray(Image.open(p/c['image']))
obs=Observation(Identity(sid,sid,'d415',f['sim_time'],'base','OpenArm MuJoCo'),im,
                np.load(p/c['depth_m']),K,np.array(f['T_base_optical']),dict(state_id=sid,time_s=f['sim_time']))
for box in [[468,195,566,305],[482,230,550,304]]:
    for r in obs.region_evidence(box,sid)['regions']:
        geom=r.get('visible_geometry',{})
        print(box,r['features']['bbox_xyxy'],geom.get('aabb_m'),geom.get('depth_mad_m'))
