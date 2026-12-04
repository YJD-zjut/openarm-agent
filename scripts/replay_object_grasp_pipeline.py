"""Saved RGB-D -> VLM coarse box -> existing recovery -> grasp preview.

This entry has no RobotBridge submit, ROS publisher, controller or CAN access.
Historical timestamps are retained, never re-stamped to pass live admission.
--infer makes a bounded number of paid GPT calls; omit it to reuse predictions.
"""
import argparse,base64,json,sys,time,zlib
from pathlib import Path
import cv2,numpy as np,yaml
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'external/openarm_agent')]
from openarm_agent.observation_client import ObservationClient
from openarm_agent.grasp_preparation import GraspPreparer,target_selection
from controllers.serial_chain_kinematics import SerialChainKinematics


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('directories',nargs='+',type=Path)
    ap.add_argument('--output',type=Path,required=True);ap.add_argument('--infer',action='store_true')
    ap.add_argument('--predictions',type=Path,help='Reuse a previous replay run without API requests')
    ap.add_argument('--config',type=Path,default=ROOT/'config/object_grasp_preview.yaml');a=ap.parse_args()
    if a.infer and a.predictions:raise ValueError('choose_inference_or_saved_predictions')
    if not 1<=len(a.directories)<=6:raise ValueError('bounded_replay_requires_1_to_6_frames')
    a.output.mkdir(parents=True,exist_ok=False);cfg=yaml.safe_load(a.config.read_text())
    kin=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right')
    H=np.array(yaml.safe_load((ROOT/'results/EASG-E03/new_handeye_20261127/candidate_hand.yaml').read_text())['calibration']['T_ee_camera']['matrix']);S=np.eye(4);S[2,3]=-.067;H=S@H
    def fk(j):return {'frame_id':cfg['base_frame'],'T_base_tcp':kin.forward(j['position']).tolist()}
    preparer=GraspPreparer(cfg,lambda snap:{'T_base_camera':np.array(snap.tcp_fk['T_base_tcp'])@H,
        'verified':False,'source':'measured-handeye candidate_hand.yaml; independent current-pose review incomplete'})
    summary=[]
    for i,directory in enumerate(a.directories):
        out=a.output/f'{i:02d}_{directory.name}';out.mkdir();print('FRAME',directory,flush=True)
        result={'source_directory':str(directory),'historical_replay':True,'hardware_commands':0,
                'input_contains_manual_target_marks':False,'generation_mode':'json_object, post-validated; not grammar-constrained decoding'}
        try:
            packet=json.load(open(directory/'d435.json'));image=(directory/'d435.jpg').read_bytes();depth=np.load(directory/'d435_depth.npy')
            packet['image']['data_base64']=base64.b64encode(image).decode();packet['depth_m_f32le_zlib_base64']=base64.b64encode(zlib.compress(depth.astype('<f4').tobytes())).decode()
            snap=ObservationClient(camera='d435',rgbd=True,fk=fk)._snapshot(packet)
            prompt=('Select the task object: red block. Return JSON with exactly skill (prepare_grasp/observe_local), '
                'target_id red_block,visible boolean,center_1000 null,bbox_1000 [left,top,right,bottom] for the WHOLE '
                'object or null,shape_hint box/cylinder/elongated/unknown,grasp_mode top_down/side/handle/undetermined,reason. '
                'Box coordinates normalized0..1000, endpoints map to pixels0..639 and0..479. '
                'Do NOT locate a top face or four corners; the geometry program does that. '
                'Choose observe_local and null box when the object cannot be reliably selected. No robot XYZ.')
            if a.infer:
                from openarm_agent.vlm import GPTBackend
                backend=GPTBackend();backend.client=backend.client.with_options(timeout=60)
                try:answer,_=backend.complete(prompt,images=[image],max_tokens=450)
                finally:result['model_call']=backend.last_call
                result.update(prompt=prompt,answer=answer)
            else:
                saved_path=(a.predictions/f'{i:02d}_{directory.name}'/'result.json') if a.predictions else directory/'coarse_target_prediction.json'
                saved=json.load(open(saved_path));answer=saved['answer'];result.update(answer=answer,inference_reused=True,prediction_source=str(saved_path),model_call=saved.get('model_call'))
            if answer.get('skill')=='prepare_grasp' and answer.get('visible') is True:
                selection=target_selection(answer);preview=preparer.prepare(snap,selection);result['preview']=preview
                pixels=cv2.imdecode(np.frombuffer(image,np.uint8),cv2.IMREAD_COLOR);box=np.array(selection['bbox_1000'])*[.639,.479,.639,.479]
                cv2.rectangle(pixels,tuple(np.rint(box[:2]).astype(int)),tuple(np.rint(box[2:]).astype(int)),(255,255,0),1)
                recovered=preview.get('recovered_top')
                if recovered:cv2.polylines(pixels,[np.rint(recovered['polygon_px']).astype(np.int32)],True,(0,255,255),2)
                elif preview.get('surface'):
                    # Numerical reprojection of the recovered depth footprint;
                    # this is not another VLM corner prediction or physical proof.
                    B=np.array(snap.tcp_fk['T_base_tcp'])@H
                    xyz=(np.asarray(preview['surface']['footprint_base_m'])-B[:3,3])@B[:3,:3]
                    intr=packet['rgbd']['intrinsics']
                    if np.all(xyz[:,2]>0):
                        uv=xyz[:,:2]/xyz[:,2,None]*[intr['fx'],intr['fy']]+[intr['ppx'],intr['ppy']]
                        cv2.polylines(pixels,[np.rint(uv).astype(np.int32)],True,(0,255,255),2)
                result['overlay_legend']={'cyan':'VLM whole-object coarse box',
                    'yellow':'automatic geometry recovery, not VLM corners; diagnostic only'}
                cv2.imwrite(str(out/'coarse_box_and_auto_surface.jpg'),pixels)
                result['outcome']=preview['status']
            else:result['outcome']='model_observe'
        except Exception as error:result.update(outcome='error',error=type(error).__name__+': '+str(error))
        (out/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2));summary.append({'source':str(directory),'outcome':result['outcome'],'reason':result.get('preview',{}).get('reason',result.get('error')),'candidates':len(result.get('preview',{}).get('candidates',[]))});print(json.dumps(summary[-1],ensure_ascii=False),flush=True)
    (a.output/'summary.json').write_text(json.dumps({'frames':summary,'hardware_commands':0,'historical_frames_not_fresh_motion_evidence':True,'independent_scene_count_not_claimed':True},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
