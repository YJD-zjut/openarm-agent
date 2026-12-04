"""Offline contact-preserving grasp adjustment and nominal finger-envelope preview.
No ROS publishers, controller clients or hardware commands. Mesh hull checks are
conservative discrete diagnostics, not complete robot collision certification.
"""
import argparse,json,struct
from pathlib import Path
import numpy as np
from scipy.optimize import least_squares, minimize, linprog
from scipy.spatial import ConvexHull
from scipy.spatial.transform import Rotation
from controllers.serial_chain_kinematics import SerialChainKinematics


def load_vertices(path):
 b=Path(path).read_bytes();n=struct.unpack_from('<I',b,80)[0]
 if len(b)!=84+50*n:raise ValueError('Expected binary STL')
 return np.unique(np.concatenate([np.frombuffer(b,dtype='<f4',count=9,offset=84+i*50+12).reshape(3,3) for i in range(n)]),axis=0).astype(float)*.001


def main():
 ap=argparse.ArgumentParser();ap.add_argument('directory',type=Path);ap.add_argument('--finger-position-m',type=float,default=.044);ap.add_argument('--report-prefix',default='contact_preserving_geometry');ap.add_argument('--trajectory-prefix',default='native_connected');a=ap.parse_args();p=a.directory
 if not 0<=a.finger_position_m<=.044:raise ValueError('Finger position outside URDF bounds')
 row=json.load(open(p/'result.json'))['rows'][0];ik=json.load(open(p/'hard_bounds_multistart_ik.json'))
 model=SerialChainKinematics.from_urdf_file('generated/v10_bimanual_stock_gravity.urdf','right')
 goal=np.array(row['key_tcp_poses']['grasp']);cube=np.array(row['candidate_cube_center_base_m']);offset=np.array([0,0,row['contact_offset_assumed_m']]);seed=ik['same_position_adjusted_orientation_candidates'][0]['q_rad']
 def cost(q):return np.linalg.norm(Rotation.from_matrix(goal[:3,:3].T@model.forward(q)[:3,:3]).as_rotvec())**2
 def contact_error(q):
  t=model.forward(q);return t[:3,3]+t[:3,:3]@offset-cube
 opt=minimize(cost,seed,method='SLSQP',bounds=list(zip(model.lower_bounds,model.upper_bounds)),constraints=[{'type':'eq','fun':contact_error}],options={'ftol':1e-12,'maxiter':300})
 if not opt.success or np.linalg.norm(contact_error(opt.x))>1e-7:raise RuntimeError('Contact-preserving adjustment did not converge')
 target=model.forward(opt.x);rot=target[:3,:3]
 mesh=load_vertices('/home/yjd/openarm_ws/src/openarm_description/meshes/ee/openarm_hand/collision/finger.stl')
 # URDF collision origin + finger joint origin - hand_to_tcp; mirror second finger.
 fingers=[]
 for sign in [1,-1]:
  v=mesh*np.array([1,sign,1]);v+=np.array([0,sign*(-.05+.006+a.finger_position_m),-.673001+.015-.067]);fingers.append(v)
 cube_axes=goal[:3,:3];half=.025
 # Cube expressed in its fitted orientation. 50 mm is the task's nominal size.
 A=np.r_[cube_axes.T,-cube_axes.T];B=np.r_[cube_axes.T@cube+half,-cube_axes.T@cube+half]
 def audit(t):
  results=[]
  for v in fingers:
   world=v@t[:3,:3].T+t[:3,3];hull=ConvexHull(world)
   feasible=linprog(np.zeros(3),A_ub=np.r_[A,hull.equations[:,:3]],b_ub=np.r_[B,-hull.equations[:,3]],bounds=[(None,None)]*3,method='highs')
   # Cube span in closing coordinate compared with entire nominal finger envelope.
   corners=np.array(np.meshgrid(*[[-half,half]]*3)).T.reshape(-1,3)@cube_axes.T+cube
   local=(corners-t[:3,3])@t[:3,:3]
   clearance=float(v[:,1].min()-local[:,1].max()) if np.mean(v[:,1])>0 else float(local[:,1].min()-v[:,1].max())
   results.append({'convex_hull_overlaps_cube':bool(feasible.success),'global_y_envelope_separation_mm':clearance*1000,'lowest_vertex_base_z_m':float(world[:,2].min()),'nominal_table_plane_clearance_mm':float(np.min((world-(cube+cube_axes[:,2]*half))@(-cube_axes[:,2]))*1000),'nominal_table_clearance_mm':float(np.min((world-(cube+cube_axes[:,2]*half))@(-cube_axes[:,2]))*1000)})
  return results
 poses={}
 for name,height in [('pregrasp',.055),('grasp',0),('lift',.105)]:
  t=target.copy();t[:3,3]+=[0,0,height];poses[name]={'tcp_matrix':t.tolist(),'contact_center_base_m':(t[:3,3]+rot@offset).tolist(),'nominal_finger_checks':audit(t)}
 descent=[]
 for z in np.linspace(.055,0,56):
  t=target.copy();t[2,3]+=z;descent.append({'height_above_grasp_mm':float(z*1000),'fingers':audit(t)})
 lo,hi=model.lower_bounds,model.upper_bounds
 # Hold the adjusted orientation through the vertical descent; solve each waypoint
 # from the previous actual mathematical solution, with only URDF hard bounds.
 ik_path=[];previous=np.array(ik['goals']['pregrasp']['solutions'][0]['q_rad'])
 for height in np.linspace(.055,0,12):
  desired=target.copy();desired[2,3]+=height
  def residual(q):
   t=model.forward(q);return np.r_[t[:3,3]-desired[:3,3],.15*Rotation.from_matrix(desired[:3,:3].T@t[:3,:3]).as_rotvec()]
  fit=least_squares(residual,np.clip(previous,lo+1e-10,hi-1e-10),bounds=(lo,hi),max_nfev=300,gtol=1e-11,ftol=1e-11,xtol=1e-11)
  previous=fit.x;t=model.forward(previous)
  pos_error=float(np.linalg.norm(t[:3,3]-desired[:3,3]));ori_error=float(np.linalg.norm(Rotation.from_matrix(desired[:3,:3].T@t[:3,:3]).as_rotvec()))
  ik_path.append({'height_mm':float(height*1000),'q_rad':previous.tolist(),'position_error_mm':pos_error*1000,'orientation_error_deg':float(np.rad2deg(ori_error)),'within_native_pose_tolerances':bool(pos_error<=.0001 and ori_error<=.001)})
 report={'status':'offline_geometry_candidate','hardware_commands':0,'source_scene_revision':row['revision'],'contact_offset_source':'Previous nominal mesh/side-photo derived assumption; not an independently measured TCP-contact transform','contact_offset_m':offset.tolist(),'measured_opening_note':'Operator reported approximately 95 mm; this is separate from nominal URDF collision mesh envelope','nominal_finger_joint_m':a.finger_position_m,'nominal_global_inner_envelope_gap_mm':float((fingers[0][:,1].min()-fingers[1][:,1].max())*1000),'orientation_change_deg':float(np.sqrt(cost(opt.x))*180/np.pi),'contact_center_residual_mm':float(np.linalg.norm(contact_error(opt.x))*1000),'tcp_translation_change_mm':((target[:3,3]-goal[:3,3])*1000).tolist(),'q_rad':opt.x.tolist(),'hard_limit_margins_deg':np.rad2deg(np.minimum(opt.x-lo,hi-opt.x)).tolist(),'key_poses':poses,'descent_discrete_samples':descent,'descent_ik_waypoints':ik_path,'descent_all_waypoints_within_native_pose_tolerances':all(x['within_native_pose_tolerances'] for x in ik_path),'nominal_descent_no_finger_hull_overlap':not any(f['convex_hull_overlaps_cube'] for s in descent for f in s['fingers']),'execution_authorized':False,'limitations':['Historical scene and candidate hand-eye; not a current target refresh','Nominal finger meshes do not include camera/bracket','No complete robot swept-volume or table-plane validation here','Contact offset remains unmeasured','Discrete hull checks do not certify continuous collision freedom','Current gripper opening must be freshly read before execution']}
 connected={}
 for name in ['pregrasp','grasp','lift']:
  file=p/f'{a.trajectory_prefix}_{name}.json'
  if not file.exists():continue
  plan=json.loads(file.read_text());samples=[]
  for left,right in zip(plan['points'][:-1],plan['points'][1:]):
   for fraction in [0,.25,.5,.75]:
    q=(1-fraction)*np.array(left['positions'])+fraction*np.array(right['positions']);t=model.forward(q)
    samples.append({'contact_center_base_m':(t[:3,3]+t[:3,:3]@offset).tolist(),'fingers':audit(t)})
  if plan['points']:
   t=model.forward(plan['points'][-1]['positions']);samples.append({'contact_center_base_m':(t[:3,3]+t[:3,:3]@offset).tolist(),'fingers':audit(t)})
  connected[name]={'error_code':plan['error_code'],'duration_s':plan['points'][-1]['time_from_start_s'] if plan['points'] else None,'discrete_samples':len(samples),'finger_hull_cube_overlap_samples':[i for i,sample in enumerate(samples) if any(f['convex_hull_overlaps_cube'] for f in sample['fingers'])],'contact_xy_max_from_cube_mm':float(max(np.linalg.norm(np.array(s['contact_center_base_m'])[:2]-cube[:2]) for s in samples)*1000) if samples else None,'note':'Interpolated joint-position sampling; no time-polynomial continuous swept-volume certificate. Lift assumes nominal open fingers and does not model attached block.'}
 report['connected_moveit_plan_diagnostics']=connected
 (p/f'{a.report_prefix}.json').write_text(json.dumps(report,indent=2))
 # Standalone scientific geometry figure, not a modified camera image.
 import matplotlib;matplotlib.use('Agg')
 import matplotlib.pyplot as plt
 fig=plt.figure(figsize=(9,7));ax=fig.add_subplot(111,projection='3d')
 from mpl_toolkits.mplot3d.art3d import Poly3DCollection
 cv=np.array(np.meshgrid(*[[-half,half]]*3)).T.reshape(-1,3)@cube_axes.T+cube
 for simplex in ConvexHull(cv).simplices:ax.add_collection3d(Poly3DCollection([cv[simplex]*1000],alpha=.2,facecolor='red',edgecolor='darkred'))
 for v in fingers:
  w=(v@rot.T+target[:3,3])*1000;h=ConvexHull(w)
  ax.add_collection3d(Poly3DCollection(w[h.simplices],alpha=.18,facecolor='gray'))
 ax.scatter(*cube*1000,c='black',label='candidate contact center')
 c=np.array(poses['pregrasp']['contact_center_base_m']);ax.plot(*np.array([c,cube]).T*1000,c='blue',label='contact-center descent')
 ax.set(xlabel='base X (mm)',ylabel='base Y (mm)',zlabel='base Z (mm)',title='Nominal open fingers / 50 mm cube\nUNVERIFIED contact offset & extrinsic; no execution')
 all_points=np.concatenate([cv,c[None,:]]+[v@rot.T+target[:3,3] for v in fingers])*1000
 center=(all_points.max(0)+all_points.min(0))/2;radius=np.max(np.ptp(all_points,axis=0))*.55
 ax.set_xlim(center[0]-radius,center[0]+radius);ax.set_ylim(center[1]-radius,center[1]+radius);ax.set_zlim(center[2]-radius,center[2]+radius)
 ax.set_box_aspect([1,1,1]);ax.legend();fig.tight_layout();fig.savefig(p/f'{a.report_prefix}.png',dpi=140);plt.close(fig)
 print(json.dumps({k:report[k] for k in ['orientation_change_deg','contact_center_residual_mm','tcp_translation_change_mm','nominal_global_inner_envelope_gap_mm','nominal_descent_no_finger_hull_overlap']},indent=2))
if __name__=='__main__':main()
