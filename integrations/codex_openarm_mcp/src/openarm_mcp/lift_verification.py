"""Baseline RGB-D evidence in the normal MCP return, never a second VLM."""
import sys
from pathlib import Path
import cv2
import numpy as np

OFFLINE=Path(__file__).resolve().parents[2]/'offline'
if str(OFFLINE) not in sys.path:sys.path.insert(0,str(OFFLINE))
from baseline_rgbd_math import cloud,plane,red_mask,percent


def decode(frame):
    meta=frame['components']['rgbd_metadata'];intr=meta['intrinsics']
    depth=np.frombuffer(frame['depth_bytes'],dtype='<f4').reshape(intr['height'],intr['width'])
    image=cv2.imdecode(np.frombuffer(frame['image_bytes'],np.uint8),cv2.IMREAD_COLOR)
    if image is None:raise ValueError('color_decode_failed')
    return {'im':image,'depth':depth,'red':red_mask(image),'meta':meta}


def evidence(before,after):
    result={'result':'uncertain','scope':'RGB-D evidence for native Codex final verification',
        'before_snapshot_id':before['snapshot_id'],'after_snapshot_id':after['snapshot_id'],
        'cross_camera_synchronized':False,'hardware_commands':0,'missing':[],
        'limitations':['Feature tracks may include depth edges; inspect forward/backward errors and displacement consistency.',
            'Fixed-camera depth evidence concerns visible surfaces; hidden bottom clearance is an inference.',
            'Wrist camera moves with the arm; its raw depth change is not world motion.',
            'FK rise and gripper stall are not object lift evidence.']}
    decoded={}
    for camera in ('d415','d435'):
        for tag,snapshot in (('before',before),('after',after)):
            try:
                frame=snapshot['frames'][camera];f=decode(frame);decoded[camera,tag]=f;q,_=cloud(f['depth'],f['meta'],f['red'])
                result[camera+'_'+tag]={'source':frame.get('source'),'revision':frame.get('revision'),
                    'timestamps':frame['components'].get('image'),'red_pixels':int(f['red'].sum()),
                    'valid_red_depth_points':len(q),'raw_depth_xyz_percentiles_m':percent(q)}
            except (KeyError,ValueError,TypeError):result['missing'].append(camera+'_'+tag+'_rgbd')
    if ('d415','before') not in decoded or ('d415','after') not in decoded:return result
    try:
        fixed={}
        for tag in ('before','after'):
            f=decoded['d415',tag];h,w=f['depth'].shape;hsv=cv2.cvtColor(f['im'],cv2.COLOR_BGR2HSV)
            mask=np.zeros((h,w),bool)
            # Same fixed table patch as baseline, scaled for the actual resolution.
            mask[round(130*h/480):round(350*h/480),round(100*w/640):round(240*w/640)]=True
            mask&=(hsv[:,:,1]<60)&(hsv[:,:,2]>80)
            points,_=cloud(f['depth'],f['meta'],mask)
            if len(points)<3:raise ValueError('table_reference_depth_missing')
            c,n,quality=plane(points)
            if tag=='before':c0,n0=c,n
            fixed[tag]={'table_point_camera_m':c.tolist(),'table_normal_camera':n.tolist(),'fit':quality,
                'table_median_residual_against_before_plane_mm':float(np.median((points-c0)@n0)*1000)}
        result['fixed_D415_table_reference']=fixed
        a,b=decoded['d415','before'],decoded['d415','after']
        if a['meta']['intrinsics']!=b['meta']['intrinsics'] or a['im'].shape!=b['im'].shape:
            raise ValueError('fixed_camera_intrinsics_or_resolution_changed')
        g0=cv2.cvtColor(a['im'],cv2.COLOR_BGR2GRAY);g1=cv2.cvtColor(b['im'],cv2.COLOR_BGR2GRAY)
        points=cv2.goodFeaturesToTrack(g0,150,.01,3,mask=a['red'].astype(np.uint8)*255)
        tracks=[]
        if points is not None:
            dest,status,_=cv2.calcOpticalFlowPyrLK(g0,g1,points,None,winSize=(21,21),maxLevel=3)
            if dest is not None:
                back,bst,_=cv2.calcOpticalFlowPyrLK(g1,g0,dest,None,winSize=(21,21),maxLevel=3)
                if back is None or bst is None:raise ValueError('backward_feature_tracking_unavailable')
                for p0,p1,pback,ok,okback in zip(points.reshape(-1,2),dest.reshape(-1,2),back.reshape(-1,2),status.ravel(),bst.ravel()):
                    if not ok or not okback:continue
                    x0,y0=np.rint(p0).astype(int);x1,y1=np.rint(p1).astype(int);h,w=b['depth'].shape
                    if not(0<=x1<w and 0<=y1<h) or not b['red'][y1,x1]:continue
                    row={'before_uv':p0.tolist(),'after_uv':p1.tolist(),'forward_backward_error_px':float(np.linalg.norm(pback-p0))}
                    xyz=[]
                    for f,x,y in ((a,x0,y0),(b,x1,y1)):
                        valid=np.zeros(f['red'].shape,bool);valid[y,x]=True;q,_=cloud(f['depth'],f['meta'],valid);xyz.append(q[0] if len(q) else None)
                    if all(q is not None for q in xyz):row.update(camera_delta_mm=((xyz[1]-xyz[0])*1000).tolist(),height_delta_against_table_mm=float((xyz[1]-xyz[0])@n0*1000))
                    tracks.append(row)
        result['D415_red_feature_tracks']={'candidate_features':0 if points is None else len(points),'tracks':tracks}
        result['verification_instruction']='Native Codex must return grasp_confirmed, grasp_failed or uncertain with cited evidence. Inspect matching quality, 3D direction consistency, table stability, current/earlier images and actual robot feedback. No RGB gap requirement if depth independently supports lift. No automatic success from track counts or FK alone.'
    except (ValueError,KeyError,TypeError,np.linalg.LinAlgError,cv2.error) as error:
        result['missing'].append(str(error))
    return result
