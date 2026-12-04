"""Fresh multimodal evidence -> existing GPT Agent. No motion/submit interface."""
import argparse,base64,json,sys,time,zlib
from pathlib import Path
from urllib.request import urlopen
import cv2,numpy as np,yaml
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'external/openarm_agent')]
from openarm_agent.vlm import GPTBackend
from controllers.serial_chain_kinematics import SerialChainKinematics
from scene.ros_backend import MoveItSceneBackend


def main():
 ap=argparse.ArgumentParser();ap.add_argument('--output',type=Path,required=True);ap.add_argument('--feedback',type=Path);a=ap.parse_args();a.output.mkdir(parents=True,exist_ok=False)
 evidence={'task':'locate red cube, grasp, transport to a visible spacious support region, release and visually verify','phase':'fresh_low_pose_after_startup','motion_commands':0,'observations':{},'operator_authorization':'Agent chooses strategies, targets, directions/distances; existing motion rules apply. New execution/contact/stop conditions require separate user approval. No previous target/table exception inherited.'}
 images=[];kin=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right')
 board=json.loads((ROOT/'results/deepseek_prepare_grasp_review/dual_board_current_1795873544/result.json').read_text())['rows'][0]
 hand=np.array(yaml.safe_load((ROOT/'results/EASG-E03/new_handeye_20261127/candidate_hand.yaml').read_text())['calibration']['T_ee_camera']['matrix']);shift=np.eye(4);shift[2,3]=-.067
 for camera,endpoint in [('d415','global_rgbd'),('d435','local_rgbd')]:
  with urlopen('http://127.0.0.1:18765/observation/'+endpoint,timeout=8) as f:d=json.load(f)
  (a.output/(camera+'.json')).write_text(json.dumps(d));picture=base64.b64decode(d['image']['data_base64']);(a.output/(camera+'.jpg')).write_bytes(picture)
  intr=d['rgbd']['intrinsics'];depth=np.frombuffer(zlib.decompress(base64.b64decode(d['depth_m_f32le_zlib_base64'])),dtype='<f4').reshape(intr['height'],intr['width']);np.save(a.output/(camera+'_depth.npy'),depth)
  valid=np.isfinite(depth)&(depth>0);scaled=np.clip(depth/1.5*255,0,255);scaled=np.nan_to_num(scaled).astype(np.uint8);viz=cv2.applyColorMap(scaled,cv2.COLORMAP_TURBO);viz[~valid]=0
  cv2.putText(viz,camera+' aligned RAW depth Z: 0..1.5m; black invalid',(5,22),cv2.FONT_HERSHEY_SIMPLEX,.45,(255,255,255),1);_,encoded=cv2.imencode('.png',viz);(a.output/(camera+'_depth.png')).write_bytes(encoded.tobytes());images.extend([picture,encoded.tobytes()])
  tcp=kin.forward(d['joint_state']['position']);base_camera=np.array(board['T_base_tcp'])@shift@hand@np.linalg.inv(np.array(board['T_d415_d435_measured'])) if camera=='d415' else tcp@shift@hand
  row={'revision':d['revision'],'joint_state':d['joint_state'],'rgbd':d['rgbd'],'T_base_tcp':tcp.tolist(),'T_base_camera':base_camera.tolist(),'valid_depth_fraction':float(valid.mean()),'depth_percentiles_m':np.percentile(depth[valid],[5,50,95]).tolist(),'calibration_limit':'historical hand-eye/common-board chain, NOT independently verified millimetre absolute positioning','image_received_ns':d['image']['received_unix_ns']}
  if camera=='d415':
   im=cv2.imdecode(np.frombuffer(picture,np.uint8),cv2.IMREAD_COLOR);hsv=cv2.cvtColor(im,cv2.COLOR_BGR2HSV);mask=(((hsv[:,:,0]<12)|(hsv[:,:,0]>170))&(hsv[:,:,1]>90)&(hsv[:,:,2]>45)).astype(np.uint8);n,lab,stats,_=cv2.connectedComponentsWithStats(mask)
   if n>1:
    index=1+np.argmax(stats[1:,cv2.CC_STAT_AREA]);x,y,w,h,area=stats[index];bbox=(np.array([x,y,x+w,y+h])/[intr['width'],intr['height'],intr['width'],intr['height']]*1000).tolist()
    from planning.object_grasp import preview_object_grasp
    cfg=yaml.safe_load((ROOT/'config/object_grasp_preview.yaml').read_text());selection={'target_id':'red_block','bbox_1000':bbox,'shape_hint':'box','grasp_mode':'auto'}
    preview=preview_object_grasp(im,depth,d['rgbd'],selection,cfg,revision=d['revision'],camera_to_base=base_camera,current_tcp=tcp,geometry_verified=False)
    (a.output/'geometry_preview.json').write_text(json.dumps(preview,indent=2));row['program_target_geometry']={k:v for k,v in preview.items() if k!='candidates'};row['candidate_strategies']=[{k:v for k,v in c.items() if k not in ('key_tcp_poses','poses')} for c in preview['candidates']];row['candidate_count']=len(preview['candidates'])
  color=cv2.imdecode(np.frombuffer(picture,np.uint8),cv2.IMREAD_COLOR);hsv_all=cv2.cvtColor(color,cv2.COLOR_BGR2HSV)
  red_all=(((hsv_all[:,:,0]<12)|(hsv_all[:,:,0]>170))&(hsv_all[:,:,1]>90)&(hsv_all[:,:,2]>45)).astype(np.uint8)
  count,labels_all,stats_all,_=cv2.connectedComponentsWithStats(red_all)
  if count>1:
   label=1+np.argmax(stats_all[1:,cv2.CC_STAT_AREA]);mask_all=labels_all==label;xx0,yy0,ww,hh,area=map(int,stats_all[label]);yy,xx=np.nonzero(mask_all&valid)
   diag={'bbox_px':[xx0,yy0,ww,hh],'component_pixels':area,'valid_depth_pixels':len(xx),'valid_depth_fraction':float(len(xx)/max(1,area)),'touches_image_border':xx0==0 or yy0==0 or xx0+ww>=intr['width'] or yy0+hh>=intr['height'],'interpretation':'largest red component; no physical contact/clearance claim'}
   if len(xx):
    rays=np.c_[(xx-intr['ppx'])/intr['fx'],(yy-intr['ppy'])/intr['fy'],np.ones(len(xx))];g=d['rgbd']['depth_from_color'];den=rays@np.array(g['z_row']);usable=den>.01
    cloud=rays[usable]*((depth[yy[usable],xx[usable]]-g['z_translation_m'])/den[usable])[:,None];points=cloud@base_camera[:3,:3].T+base_camera[:3,3]
    if len(points):diag.update(raw_red_base_percentiles_m=np.percentile(points,[5,50,95],axis=0).tolist(),base_point_samples_m=points[np.linspace(0,len(points)-1,min(32,len(points)),dtype=int)].tolist())
   row['red_RGBD_diagnostic']=diag
  evidence['observations'][camera]=row
 import rclpy
 from sensor_msgs.msg import JointState
 from controller_manager_msgs.srv import ListControllers
 rclpy.init();node=rclpy.create_node('agent_multimodal_readonly_evidence');states=[];node.create_subscription(JointState,'/joint_states',states.append,10)
 try:
  end=time.monotonic()+3
  while not states and time.monotonic()<end:rclpy.spin_once(node,timeout_sec=.05)
  evidence['full_joint_state']={'name':list(states[-1].name),'position':list(states[-1].position)} if states else {'unavailable':True}
  evidence['planning_scene']=MoveItSceneBackend(node,timeout_sec=4).read()
  c=node.create_client(ListControllers,'/controller_manager/list_controllers')
  if c.wait_for_service(timeout_sec=3):
   f=c.call_async(ListControllers.Request());rclpy.spin_until_future_complete(node,f,timeout_sec=4)
   if f.done() and f.result():evidence['controllers']={x.name:x.state for x in f.result().controller}
 finally:node.destroy_node();rclpy.shutdown()
 (a.output/'evidence.json').write_text(json.dumps(evidence,indent=2))
 prompt='''You are the existing OpenArm GPT visual manipulation Agent, making the next task decision. Images in order: fixed D415 RGB, D415 aligned depth visualization, wrist D435 RGB, D435 aligned depth visualization. Full numeric depth metadata, transforms, measured joints/finger state, program geometry, global planning scene and controllers follow. Raw RGB-D is archived per revision. Startup originated at hanging pose and passed existing holds. Use the CURRENT measured joints/FK and explicit execution history: later stages may already have moved the RIGHT arm. Do not assume it is still low or that no action occurred. Completed stage history is in feedback. No action is in progress during this decision. LEFT remains unconfigured; do not use left. Do not infer that a cube is already held from the historical successful trial. Previous trial success is not current evidence. Model preview blocker labels describe calibration/geometry uncertainty, not newly approved execution thresholds. Do not fabricate calibration, metric coordinates or collision approval. The program will compute precise geometry, IK and collision-aware paths using measured gripper state. Choose the target and next skill/strategy; do not request human directional/mm decisions. Use the CURRENT measured finger joint and completed action history; do NOT assume near-closed or full-open. Any additional opening would require the existing collision checks; do not repeat a completed opening. No new contact exception is available. Real transport/place dispatch and post-place vision are still under integration; do not claim the complete task already executable. Return JSON {"next_skill":"prepare_grasp"|"observe_global"|"observe_local"|"move_to_observation_pose"|"stop","target_id":string|null,"bbox_1000":[x0,y0,x1,y1]|null,"grasp_strategy":"top_down"|"oblique"|"side"|"auto"|null,"place_region_polygon_1000":[[x,y],...]|null,"needs_open_gripper":bool,"reason":string,"uncertainties":[],"requested_program_checks":[]}. Coordinates above are image coordinates normalized 0..1000, NOT robot coordinates. Choose based on observations. EVIDENCE:\n'''+json.dumps(evidence)
 if a.feedback:
  feedback=json.loads(a.feedback.read_text());evidence['previous_program_feedback']=feedback
  if feedback.get('current_phase'):prompt += '\nCURRENT TASK PHASE: '+feedback['current_phase']
  if feedback.get('plan_observation_reference'):
   reference=Path(feedback['plan_observation_reference']);images.extend([(reference/'d415.jpg').read_bytes(),(reference/'d435.jpg').read_bytes()]);prompt += '\nImages 5 and 6 are D415 and D435 reference RGB at planning-source revision. Compare with current images; no arm motion since them. Do not require equal frame UUIDs as a new execution condition.'
  prompt += '\nFOLLOW-UP: The task history and preceding program checks are supplied below. Completed actions must not be repeated because of an older planning hypothesis. Here are its requested checks, evaluated by the program: '+json.dumps(feedback)+'\nChoose the NEXT stage as JSON {next_skill: open_gripper|approach|prepare_grasp|move_to_observation_pose|observe_global|observe_local|stop, candidate_index:integer|null, target_id:string, reason:string, uncertainties:[]}. open_gripper means finish the existing slow full-open skill at the currently checked pose, not closure, descent or task success. Select only candidates whose supplied program feedback passed; IK is not trajectory approval. New RGB-D evidence above is the current view; Each path is bound to its stated source revision. Frame IDs change on every camera frame; that alone is not proof the object moved. Use current images, geometry and any reference comparisons to judge whether the bound target remains applicable. Do not command approach before gripper configuration and entire path are checked.'
 (a.output/'prompt.txt').write_text(prompt);backend=GPTBackend();result={'motion_commands':0}
 try:
  answer,_=backend.complete(prompt,images=images,max_tokens=1500);result.update(answer=answer,call=backend.last_call)
 except Exception as e:result.update(error=str(e),call=backend.last_call)
 (a.output/'decision.json').write_text(json.dumps(result,indent=2,ensure_ascii=False));print(json.dumps({'output':str(a.output),**result},ensure_ascii=False))
if __name__=='__main__':main()
