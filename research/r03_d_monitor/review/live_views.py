"""Post-run sensor audit only. Never advance time or pass evaluator state to policy."""
import json,sys,base64,hashlib
from pathlib import Path
from PIL import Image
import numpy as np
from model import make,mj
from plan import fk
from vision import detect
from rua_perception.body_profile import openarm_sample

def audit(folder):
    def read(name):
        return json.loads((folder/name).read_text())
    model=make(read('config.json'))
    data=mj.MjData(model)
    evidence={}
    for req in folder.glob('*.request.json'):
        for item in read(req.name)['messages']:
            if isinstance(item.get('content'),list):
                for part in item['content']:
                    if part['type']=='image_url':
                        raw=base64.b64decode(part['image_url']['url'].split(',',1)[1],validate=True)
                        evidence.setdefault(hashlib.sha256(raw).hexdigest(),set()).add(int(req.name.split('.')[0]))
    rows=[]
    for file in folder.glob('*.body.json'):
        b=openarm_sample(read(file.name))
        sid=b['state_id']
        packet=read(sid+'.json')
        assert packet['sim_time']==b['time_s'] and packet['snapshot_id']==sid
        assert b['joints']==packet['joint_state']
        data.qpos[:18]=b['joints']['position']
        data.qvel[:18]=b['joint_velocity']
        data.time=b['time_s']
        mj.mj_forward(model,data)
        jac=np.zeros((3,model.nv))
        mj.mj_jacBody(model,data,jac,None,model.body('openarm_right_hand_tcp').id)
        assert np.allclose(jac@data.qvel,b['velocity_m_s'],atol=1e-10,rtol=0)
        assert np.allclose(fk(data),packet['tcp_pose']['T_base_tcp'],atol=1e-10,rtol=0)
        assert np.allclose(fk(data)[:3,3],b['tcp_m'],atol=1e-10,rtol=0)
        for n,frame in packet['frames'].items():
            T=np.array(frame['T_base_optical'])
            assert frame['sim_time']==data.time
            cam=data.camera(n)
            assert np.allclose(cam.xpos,T[:3,3],atol=1e-10,rtol=0)
            assert np.allclose(cam.xmat.reshape(3,3)@np.diag([1,-1,-1]),T[:3,:3],atol=1e-10,rtol=0)
            path=folder/frame['components']['image']
            h=hashlib.sha256(path.read_bytes()).hexdigest()
            rgb=np.array(Image.open(path))
            z=np.load(folder/frame['components']['depth_m'])
            assert z.shape==rgb.shape[:2]
            red=detect((rgb,z,T),n)
            rows.append(dict(sid=sid,time=data.time,camera=n,tcp=b['tcp_m'],camera_m=cam.xpos.tolist(),
                             image_sha256=h,matching_request_images=sorted(evidence.get(h,[])),
                             red_top_estimate=red,depth_valid=int(np.sum(z>0))))
    return sorted(rows,key=lambda r:(r['time'],r['camera']))

if __name__=='__main__':
    if not __debug__:raise SystemExit('requires assertions')
    print(json.dumps(audit(Path(sys.argv[1])),indent=2))
