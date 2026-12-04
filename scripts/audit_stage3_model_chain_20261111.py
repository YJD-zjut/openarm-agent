"""Read-only file/log audit of arm mapping, geometry, FK and gravity consistency."""
import json,sys,inspect,hashlib,xml.etree.ElementTree as E
from pathlib import Path
import numpy as np,PyKDL as kdl,yaml
from scipy.spatial.transform import Rotation
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from controllers.serial_chain_kinematics import SerialChainKinematics,_xyz_rpy_transform,_axis_angle_transform
from calibration.homing_hardware import make_gravity_chain
OUT=ROOT/'results/mit_diagnosis_20261111/model_chain_audit'

def joints(tree):
 result={}
 for j in tree.findall('joint'):
  o=j.find('origin');axis=j.find('axis');limit=j.find('limit')
  result[j.attrib['name']]={'type':j.attrib['type'],'parent':j.find('parent').attrib['link'],'child':j.find('child').attrib['link'],'xyz':[float(x) for x in (o.get('xyz','0 0 0') if o is not None else '0 0 0').split()],'rpy':[float(x) for x in (o.get('rpy','0 0 0') if o is not None else '0 0 0').split()],'axis':[float(x) for x in axis.get('xyz').split()] if axis is not None else None,'limit':{k:float(v) for k,v in limit.attrib.items()} if limit is not None else None}
 return result

def compare(a,b):
 return [{'joint':n,'field':key,'a':a[n][key],'b':b[n][key]} for n in a.keys()&b.keys() for key in a[n] if a[n][key]!=b[n][key]]

def chain(side):
 if side=='right':return make_gravity_chain(ROOT/'generated/v10_bimanual_stock_gravity.urdf')
 ns={};exec(inspect.getsource(make_gravity_chain).replace('openarm_right_hand','openarm_left_hand'),dict(make_gravity_chain.__globals__),ns);return ns['make_gravity_chain'](ROOT/'generated/v10_bimanual_stock_gravity.urdf')

def energy(kin,q):
 values=dict(zip(kin.joint_names,q));T=np.eye(4);U=0.
 for j in kin.chain:
  origin=j.origin;T=T@_xyz_rpy_transform(origin.xyz or [0]*3,origin.rpy or [0]*3)
  if j.joint_type in ['revolute','continuous']:T=T@_axis_angle_transform(j.axis,float(values.get(j.name,0)))
  mass=kin.robot.link_map[j.child].inertial
  if mass is not None:
   com=mass.origin.xyz if mass.origin is not None and mass.origin.xyz is not None else [0]*3;U+=float(mass.mass)*9.81*(T@np.r_[com,1])[2]
 return U

def main():
 model=ROOT/'generated/v10_bimanual_stock_gravity.urdf';tree=E.parse(model).getroot();js=joints(tree);result={'read_only':True,'hardware_commands_sent':0,'model_sha256':hashlib.sha256(model.read_bytes()).hexdigest(),'geometry_comparison':{},'arm_diagnostics':{},'mirror':{},'tcp_sensitivity':{},'inertial_notes':{},'runtime_mapping':{}}
 configs={'active_left':'generated/stage3_left_comparison_20261111/staging/left_only_unconfigured.yaml','last_right':'generated/stage3_encoder_observer_20261109/staging/right_hand_unconfigured.yaml'}
 for label,f in configs.items():
  p=yaml.safe_load((ROOT/f).read_text());desc=p['controller_manager']['ros__parameters']['robot_description'];t=E.fromstring(desc);result['geometry_comparison'][label]=compare(js,joints(t));result['runtime_mapping'][label]={'hardware':{h.attrib['name']:{v.attrib['name']:v.text for v in h.findall('hardware/param')} for h in t.findall('ros2_control')},'left_controller_joints':p.get('left_forward_position_controller',{}),'right_controller_joints':p.get('right_forward_position_controller',{})}
 local=OUT/'upstream_local_expanded.urdf';up=E.parse(local).getroot();result['geometry_comparison']['local_xacro_expansion']=compare(js,joints(up));rng=np.random.default_rng(1111);kin={side:SerialChainKinematics.from_urdf_file(model,side) for side in ['left','right']};dyn={};chains={};poses={}
 for side in ['left','right']:
  k=kin[side];ch=chain(side);chains[side]=ch;solver=kdl.ChainDynParam(ch,kdl.Vector(0,0,-9.81));dyn[side]=solver;fk=kdl.ChainFkSolverPos_recursive(ch);fkmax=gravmax=0.;poses[side]=[]
  for _ in range(20):
   q=k.lower_bounds+.1+(k.upper_bounds-k.lower_bounds-.2)*rng.random(7);qa,tau=kdl.JntArray(7),kdl.JntArray(7)
   for j in range(7):qa[j]=q[j]
   fr=kdl.Frame();assert fk.JntToCart(qa,fr)>=0 and solver.JntToGravity(qa,tau)>=0;T=np.eye(4);T[:3,:3]=[[fr.M[i,j] for j in range(3)] for i in range(3)];T[:3,3]=[fr.p[i] for i in range(3)];T[:3,3]+=T[:3,:3]@np.array([0,0,.067]);fkmax=max(fkmax,float(np.max(abs(T-k.forward(q)))))
   gnum=[]
   for j in range(7):
    delta=np.zeros(7);delta[j]=1e-6;gnum.append((energy(k,q+delta)-energy(k,q-delta))/2e-6)
   gravmax=max(gravmax,float(np.max(abs(np.array(gnum)-[tau[j] for j in range(7)]))));poses[side].append(q)
  result['arm_diagnostics'][side]={'chain_joint_names':k.joint_names,'max_numpy_vs_KDL_FK_matrix_error':fkmax,'max_potential_gradient_vs_KDL_gravity_Nm':gravmax,'poses':20,'TCP_fixed_transform':js[f'openarm_{side}_hand_tcp_joint'],'chain_mass_to_hand_kg':sum(ch.getSegment(i).getInertia().getMass() for i in range(ch.getNrOfSegments()))}
 signs=np.array([-1,-1,-1,1,-1,-1,-1]);S=np.diag([1,-1,1]);fkmax=0;gmax=np.zeros(7)
 for q in poses['right']:
  ql=q*signs;Tr=kin['right'].forward(q);Tl=kin['left'].forward(ql);expect=Tr.copy();expect[:3,3]=S@Tr[:3,3];expect[:3,:3]=S@Tr[:3,:3]@S;fkmax=max(fkmax,float(np.max(abs(Tl-expect))));gs={}
  for side,pose in [('left',ql),('right',q)]:
   a,b=kdl.JntArray(7),kdl.JntArray(7)
   for j in range(7):a[j]=pose[j]
   dyn[side].JntToGravity(a,b);gs[side]=np.array([b[j] for j in range(7)])
  gmax=np.maximum(gmax,abs(gs['left']-gs['right']*signs))
 result['mirror']={'q_left_from_right_signs':signs.tolist(),'FK_max_error':fkmax,'gravity_mirror_max_difference_Nm':gmax.tolist(),'caution':'Hand inertial COM is copied rather than exact mirrored; gravity symmetry need not be exact; physical assembly not inspected.'}
 for label,f in [('FF_off_low','left_Y_isolated_metrics.json'),('FF_on_raised','left_Y_gravity_metrics.json')]:
  m=json.loads((ROOT/'results/mit_diagnosis_20261111'/f).read_text());a=m['left_hold_tails']['y5_out_hold']['actual_q_mean'];b=m['left_hold_tails']['y20_back_hold']['actual_q_mean'];Ta,Tb=kin['left'].forward(a),kin['left'].forward(b);dR=Tb[:3,:3]-Ta[:3,:3];dy=m['task_diagnostic']['same5mm_reference_FK_difference_mm'][1]/1000;theta=Rotation.from_matrix(Ta[:3,:3].T@Tb[:3,:3]).magnitude();J=kin['left'].numerical_jacobian(np.array(a))[:3];result['tcp_sensitivity'][label]={'rotation_difference_deg':float(np.degrees(theta)),'max_displacement_from_10mm_TCP_offset_error_mm':float(np.linalg.norm(dR,2)*10),'minimum_TCP_offset_norm_to_cancel_Y_residual_m':float(abs(dy)/np.linalg.norm(dR[1])) if np.linalg.norm(dR[1]) else None,'one_code_pair_position_uncertainty_bound_per_axis_mm':(np.sum(abs(J),axis=1)*25/65535*1000).tolist(),'actual_joint_difference_codes':((np.array(b)-a)/(25/65535)).tolist()}
 for side in ['left','right']:
  hand=tree.find(f"link[@name='openarm_{side}_hand']");uphand=up.find(f"link[@name='openarm_{side}_hand']");result['inertial_notes'][side]={'gravity_model_hand_mass_kg':float(hand.find('inertial/mass').get('value')),'local_xacro_hand_mass_kg':float(uphand.find('inertial/mass').get('value')),'gravity_hand_COM_m':[float(x) for x in hand.find('inertial/origin').get('xyz').split()],'local_xacro_hand_COM_m':[float(x) for x in uphand.find('inertial/origin').get('xyz').split()],'inertia_tensor_kept_from_estimated_payload':hand.find('inertial/inertia').attrib==uphand.find('inertial/inertia').attrib,'finger_branches_remain':len([j for j in tree.findall('joint') if j.find('parent').get('link')==f'openarm_{side}_hand' and 'finger' in j.attrib['name']])}
 result['limits']={side:{f'J{i}':js[f'openarm_{side}_joint{i}']['limit'] for i in range(1,8)} for side in ['left','right']};result['world_mounts']=[js[n] for n in js if js[n]['child']=='openarm_body_link0'];(OUT/'audit.json').write_text(json.dumps(result,indent=2));print(json.dumps({k:v for k,v in result.items() if k not in ['runtime_mapping','limits']},indent=2))
if __name__=='__main__':main()
