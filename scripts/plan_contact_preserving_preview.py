import json,subprocess,os
from pathlib import Path
from scipy.spatial.transform import Rotation
p=Path('results/gpt_agent_api_review/gpt_6_2_sol/completion_depth_1795929130/original_handeye_recomputed');r=json.load(open(p/'contact_preserving_geometry.json'));previous=json.load(open(p/'native_contact_preserving_pregrasp.json'))['points'][-1]['positions'];requests=[]
for name in ['grasp','lift']:
 t=r['key_poses'][name]['tcp_matrix'];rpy=Rotation.from_matrix([x[:3] for x in t[:3]]).as_euler('xyz');out=p/f'native_connected_{name}.json'
 args=['generated/native_moveit_pose_preview/build/native_pose_preview']+[str(t[i][3]) for i in range(3)]+list(map(str,rpy))+[str(out),'--ros-args','--params-file','/tmp/openarm-native-planning.yaml']
 env=dict(os.environ,OPENARM_PREVIEW_START_JOINTS=','.join(map(str,previous)));requests.append({'stage':name,'start_q_rad':previous,'args':args})
 with (p/f'native_connected_{name}.log').open('w') as f:ret=subprocess.run(args,env=env,stdout=f,stderr=subprocess.STDOUT,timeout=45)
 print(name,ret.returncode,flush=True)
 if ret.returncode:break
 previous=json.load(open(out))['points'][-1]['positions']
(p/'native_connected_requests.json').write_text(json.dumps(requests,indent=2))
