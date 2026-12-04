"""Nominal finger/cube check for recorded physical orientation. No hardware I/O."""
import json,struct
from pathlib import Path
import numpy as np
from scipy.spatial import ConvexHull
from scipy.optimize import linprog
from scipy.spatial.transform import Rotation
p=Path('results/gpt_agent_api_review/gpt_6_2_sol/pregrasp_refresh_1795935106');ref=json.load(open(p/'reference_orientation_ik.json'));primary=json.load(open(p/'local_primary_geometry.json'));target=np.array(ref['target_tcp_matrix']) if 'target_tcp_matrix' in ref else None
R=np.array(json.load(open(p/'physical_reference_reuse_review.json'))['reference_tcp_matrix'])[:3,:3];center=np.array(json.load(open(p/'current_reachable_contact_candidate.json'))['center_base_m']);offset=np.array([0,0,.0134202646484]);target=np.eye(4);target[:3,:3]=R;target[:3,3]=center-R@offset
ideal=np.array(primary['rows'][0]['grasp_candidates'][0]['key_tcp_poses']['grasp'])[:3,:3];half=.025;cube=np.array(np.meshgrid(*[[-half,half]]*3)).T.reshape(-1,3)@ideal.T+center
b=Path('/home/yjd/openarm_ws/src/openarm_description/meshes/ee/openarm_hand/collision/finger.stl').read_bytes();n=struct.unpack_from('<I',b,80)[0];mesh=np.unique(np.concatenate([np.frombuffer(b,dtype='<f4',count=9,offset=84+i*50+12).reshape(3,3) for i in range(n)]),axis=0)*.001
A=np.r_[ideal.T,-ideal.T];B=np.r_[ideal.T@center+half,-ideal.T@center+half];fingers=[]
for sign in [1,-1]:
 v=mesh*np.array([1,sign,1]);v=v+[0,sign*(-.05+.006+.044),-.673001+.015-.067];fingers.append(v)
def check(t):
 local=(cube-t[:3,3])@R;rows=[]
 for v in fingers:
  world=v@R.T+t[:3,3];h=ConvexHull(world);hit=linprog(np.zeros(3),A_ub=np.r_[A,h.equations[:,:3]],b_ub=np.r_[B,-h.equations[:,3]],bounds=[(None,None)]*3,method='highs').success
  gap=v[:,1].min()-local[:,1].max() if v[:,1].mean()>0 else local[:,1].min()-v[:,1].max()
  rows.append({'nominal_finger_hull_cube_overlap':bool(hit),'closing_axis_envelope_separation_mm':float(gap*1000)})
 return rows
out={'hardware_commands':0,'execution_authorized':False,'reference_orientation_preserved':True,'contact_offset_assumed_m':offset.tolist(),'grasp_tcp_matrix':target.tolist(),'closing_axis_vertical_component':float(R[2,1]),'approach_axis_vertical_component':float(R[2,2]),'open_fingers_at_candidate':check(target),'approach_samples':[]}
for d in np.linspace(.055,0,56):
 t=target.copy();t[:3,3]-=R[:,2]*d;out['approach_samples'].append({'distance_before_grasp_mm':float(d*1000),'finger_checks':check(t)})
# Sweep a virtual jaw opening to identify first stock-mesh contact on each side.
closure=[]
for opening in np.linspace(.044,0,89):
 originals=fingers;fingers=[v+np.array([0,sign*(opening-.044),0]) for v,sign in zip(originals,[1,-1])]
 closure.append({'single_joint_opening_mm':float(opening*1000),'finger_checks':check(target)})
 fingers=originals
out['virtual_closure_first_overlap_mm']=[next((sample['single_joint_opening_mm'] for sample in closure if sample['finger_checks'][i]['nominal_finger_hull_cube_overlap']),None) for i in [0,1]]
out['virtual_closure_samples']=closure
out['overlap_sample_count']=sum(any(x['nominal_finger_hull_cube_overlap'] for x in s['finger_checks']) for s in out['approach_samples']);out['limitations']=['Assumed TCP-to-contact offset is not validated by old closure','Only stock finger meshes; camera/bracket and real contact patch not certified','Old direction is a demonstrated local reference, not necessarily top-down','No physical contact calibration or grasp success implied']
(p/'reference_orientation_finger_review.json').write_text(json.dumps(out,indent=2));print({k:out[k] for k in ['closing_axis_vertical_component','approach_axis_vertical_component','open_fingers_at_candidate','overlap_sample_count']})
