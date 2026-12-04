"""Static shared-board RGB-D check; no motion or calibration deployment."""
import sys,json,time
from pathlib import Path
import cv2,numpy as np,yaml
from scipy.spatial.transform import Rotation
from preview_current_dual_rgbd_grasp import capture
from controllers.serial_chain_kinematics import SerialChainKinematics
p=Path('results/gpt_agent_api_review/gpt_6_2_sol')/f'current_dual_board_{int(time.time())}';p.mkdir();rows=[]
m=SerialChainKinematics.from_urdf_file('generated/v10_bimanual_stock_gravity.urdf','right');h=np.array(yaml.safe_load(Path('results/EASG-E03/new_handeye_20261127/candidate_hand.yaml').read_text())['calibration']['T_ee_camera']['matrix']);shift=np.eye(4);shift[2,3]=-.067;H=shift@h;history=json.load(open('results/deepseek_prepare_grasp_review/dual_board_current_1795873544/result.json'))['rows'][0];G=np.array(history['T_base_tcp'])@H@np.linalg.inv(np.array(history['T_d415_d435_measured']))
for trial in range(3):
 out=p/f'pair_{trial}';out.mkdir();row={}
 for c,path in [('d435','/observation/local_rgbd'),('d415','/observation/global_rgbd')]:
  packet,jpeg=capture(out,c,path);im=cv2.imdecode(np.frombuffer(jpeg,np.uint8),cv2.IMREAD_COLOR);k=packet['rgbd']['intrinsics'];K=np.array([[k['fx'],0,k['ppx']],[0,k['fy'],k['ppy']],[0,0,1.]])
  candidates=[]
  for legacy in [False,True]:
   board=cv2.aruco.CharucoBoard((5,7),.030,.022,cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_5X5_100));board.setLegacyPattern(legacy);params=cv2.aruco.CharucoParameters();params.cameraMatrix=K;params.distCoeffs=np.array(k['coeffs']);det=cv2.aruco.CharucoDetector(board,params);corners,ids,_,_=det.detectBoard(im)
   if ids is None or len(ids)<6:continue
   obj,pixels=board.matchImagePoints(corners,ids);ok,rv,tv=cv2.solvePnP(obj,pixels,K,np.array(k['coeffs']))
   if not ok:continue
   T=np.eye(4);T[:3,:3]=cv2.Rodrigues(rv)[0];T[:3,3]=tv.ravel();rms=float(np.sqrt(np.mean(np.sum((cv2.projectPoints(obj,rv,tv,K,np.array(k['coeffs']))[0]-pixels)**2,axis=-1))))
   depth=np.load(out/f'{c}_depth.npy');deltas=[]
   for point,pixel in zip(obj.reshape(-1,3),pixels.reshape(-1,2)):
    x,y=np.rint(pixel).astype(int);patch=depth[max(y-2,0):y+3,max(x-2,0):x+3];valid=patch[np.isfinite(patch)&(patch>0)]
    if len(valid):
     ray=np.array([(pixel[0]-k['ppx'])/k['fx'],(pixel[1]-k['ppy'])/k['fy'],1]);g=packet['rgbd']['depth_from_color'];z=(np.median(valid)-g['z_translation_m'])/(ray@np.array(g['z_row']));deltas.append(float((z-(T[:3,:3]@point+T[:3,3])[2])*1000))
   candidates.append({'legacy':legacy,'corners':len(ids),'rms_px':rms,'T_camera_board':T.tolist(),'depth_minus_PnP_z_mm':deltas,'median_depth_minus_PnP_z_mm':float(np.median(deltas)) if deltas else None})
  candidates.sort(key=lambda x:(-x['corners'],x['rms_px']));row[c]={'candidates':candidates,'revision':packet['revision'],'color_time_ms':packet['rgbd']['color_timestamp_ms']}
  if candidates:
   best=candidates[0];T=np.array(best['T_camera_board']);cv2.drawFrameAxes(im,K,np.array(k['coeffs']),cv2.Rodrigues(T[:3,:3])[0],T[:3,3],.05)
  cv2.imwrite(str(out/f'{c}_board.jpg'),im)
  if c=='d435':current=m.forward(packet['joint_state']['position'])@H
 if all(row[c]['candidates'] for c in ['d415','d435']):
  a=np.array(row['d415']['candidates'][0]['T_camera_board']);b=np.array(row['d435']['candidates'][0]['T_camera_board']);measured=a@np.linalg.inv(b);predicted=np.linalg.inv(G)@current;err=np.linalg.inv(measured)@predicted
  row['comparison']={'translation_difference_mm':float(np.linalg.norm(err[:3,3])*1000),'rotation_difference_deg':float(Rotation.from_matrix(err[:3,:3]).magnitude()*180/np.pi),'T_d415_d435_current_board':measured.tolist(),'cross_camera_color_skew_ms':row['d415']['color_time_ms']-row['d435']['color_time_ms']}
 rows.append(row)
(p/'result.json').write_text(json.dumps({'hardware_commands':0,'calibration_deployed':False,'rows':rows},indent=2));print('OUTPUT',p);print(json.dumps([{'counts':{c:[x['corners'] for x in r[c]['candidates']] for c in ['d415','d435']},'comparison':r.get('comparison'),'depth_median_mm':{c:r[c]['candidates'][0]['median_depth_minus_PnP_z_mm'] if r[c]['candidates'] else None for c in ['d415','d435']}} for r in rows],indent=2))
