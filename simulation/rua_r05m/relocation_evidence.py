"""Original task-effect dimensions; no fixed destination or new success threshold."""
import json,os,subprocess,time
from pathlib import Path
import numpy as np

def main(root):
 p=Path(root);out=Path(os.environ['R04_OUTPUT'])
 trial={'4c51a835d1ab49c98b7a7f71f49f4da4':'A16','c51614bb3fd84045bcf5a0f5c7ff15b4':'A17'}[p.name]
 while subprocess.run(['systemctl','--user','is-active','--quiet','evorua-R05M-M05-'+trial]).returncode==0:time.sleep(2)
 assert (p/'events.json').exists()
 ev=json.loads((p/'events.json').read_bytes());cfg=json.loads((p/'config.json').read_bytes());ops=json.loads((p/'operations.json').read_bytes());stages=json.loads((p/'stages.json').read_bytes());contacts=json.loads((p/'contacts.json').read_bytes());layout=json.loads((p/'layout.json').read_bytes())
 assert cfg['case']=='R05F01-relocate' and 'zone' not in cfg and len(cfg['objects'])==1
 with np.load(p/'physics.npz',allow_pickle=False) as a:t=a['time'];q=a['qpos']
 ix=np.flatnonzero(t<=ev['sim_s']+1e-9);assert len(ix)
 xyz=q[:,layout['block0']:layout['block0']+3];base=xyz[min(40,len(xyz)-1)];last=ix[-1]
 def state(i):
  names={n for pair in contacts[i] if 'block0' in pair for n in pair}
  return dict(table='front_table' in names,left='openarm_right_left_finger_collision' in names,right='openarm_right_right_finger_collision' in names,contact_names=sorted(names))
 tail=[]
 for i in ix[::-1]:
  s=state(i)
  if not s['table'] or s['left'] or s['right']:break
  tail.append(int(i))
 release=[s for s in stages if s['label']=='release' and 'actual_tcp' in s]
 retreat=None
 if release and ops and ops[-1].get('actual_after'):
  release_tcp=np.array(release[-1]['actual_tcp'])[:3,3];end_tcp=np.array(ops[-1]['actual_after']['tcp_pose']['T_base_tcp'])[:3,3];delta=end_tcp-release_tcp
  retreat=dict(delta_base_m=delta.tolist(),distance_m=float(np.linalg.norm(delta)),source='Encoder-FK operation endpoint versus last actual release stage, not external clearance or proof all intervening paths safe.')
 result=dict(contributor='Monitor',run=p.name,original_task=json.loads((p/'0.request.json').read_bytes())['messages'][1]['content'],actual_termination=ev['termination'],agent_end_s=ev['sim_s'],sample_end_s=float(t[-1]),target_initial_m=base.tolist(),target_pre_answer_m=xyz[last].tolist(),target_pre_answer_displacement_m=(xyz[last]-base).tolist(),target_pre_answer_max_lift_m=float((xyz[ix,2]-base[2]).max()),last_contact_state=state(last),pre_answer_table_without_pad_tail_samples=len(tail),pre_answer_table_without_pad_tail_s=float(t[tail[0]]-t[tail[-1]]) if tail else 0.,pre_answer_tail_position_span_m=np.ptp(xyz[tail],axis=0).tolist() if tail else None,actual_release_stage_count=len(release),release_to_last_tcp=retreat,operations=[dict(tool=o.get('tool'),status=o.get('status'),partial=o.get('partial'),halted=o.get('halted')) for o in ops],postdecision_passive_samples=len(t)-len(ix),model_calls=0,physical_integrations=0,task_success=None,scope='Physical task-effect dimensions for an unspecified destination, no imposed15mm zone or invented displacement/retreat threshold. Release stage is a software event; independent no-pad/table temporal evidence separate. No contact does not certify full clearance; FK is not external pose measurement. Raw values require image/trajectory review and original strict evaluator alongside; no automatic reward/learning label. Postdecision samples excluded from pre-answer dimensions, unknown preserved.')
 carried=[]
 for i in ix[::-1]:
  s=state(i)
  if s['table'] or not (s['left'] and s['right']) or xyz[i,2]-base[2]<=.05:break
  carried.append(int(i))
 result['pre_terminal_bilateral_no_table_over50mm_samples']=len(carried)
 result['pre_terminal_bilateral_no_table_over50mm_s']=float(t[last]-t[carried[-1]]) if carried else 0.
 result['last_sample_before_terminal_s']=float(t[last])
 result['wall_s']=ev['wall_s']
 (out/'audit.json').write_text(json.dumps(result,indent=2));print('original relocation, support, pad separation, release and retreat dimensions recorded without new destination threshold')
if __name__=='__main__':
 import sys
 main(sys.argv[1])
