import json,subprocess,os
from pathlib import Path
from scipy.spatial.transform import Rotation
p=Path('results/gpt_agent_api_review/gpt_6_2_sol/live_dual_retry_1795932517');review=p/'reachable_geometry_review';r=json.load(open(p/'current_reachable_contact_candidate.json'));previous=None;summary={}
for name in ['pregrasp','grasp','lift']:
 t=r['key_tcp_poses'][name];rpy=Rotation.from_matrix([x[:3] for x in t[:3]]).as_euler('xyz');outfile=review/f'native_connected_{name}.json'
 args=['generated/native_moveit_pose_preview/build/native_pose_preview']+[str(t[i][3]) for i in range(3)]+list(map(str,rpy))+[str(outfile),'--ros-args','--params-file','/tmp/openarm-native-planning.yaml'];env=os.environ.copy();env.pop('OPENARM_PREVIEW_START_JOINTS',None)
 if previous is not None:env['OPENARM_PREVIEW_START_JOINTS']=','.join(map(str,previous))
 with (review/f'native_connected_{name}.log').open('w') as f:ret=subprocess.run(args,stdout=f,stderr=subprocess.STDOUT,timeout=45,env=env)
 summary[name]={'process_returncode':ret.returncode,'start':'fresh MoveIt monitored state' if previous is None else 'preceding planned endpoint','execution_authorized':False};print(name,ret.returncode,flush=True)
 if ret.returncode:break
 plan=json.load(open(outfile));previous=plan['points'][-1]['positions'];summary[name].update(duration_s=plan['points'][-1]['time_from_start_s'],point_count=len(plan['points']))
(review/'connected_planning_summary.json').write_text(json.dumps(summary,indent=2))
