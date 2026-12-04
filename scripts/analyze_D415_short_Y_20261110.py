"""Independent RGB-D rigid gripper-feature tracking. No FK/ROS/CAN inputs."""
import argparse,json,math
from pathlib import Path
import cv2,numpy as np

PATCHES=[(1042,321,1102,363),(1118,252,1141,273),(884,341,906,359),(967,265,993,285)]

def points3d(depth,uv,intr,scale):
    result=[]
    for x,y in uv:
        x,y=int(round(x)),int(round(y));p=depth[max(0,y-2):y+3,max(0,x-2):x+3].astype(float)*scale;v=p[p>0]
        if len(v)<9 or np.percentile(v,90)-np.percentile(v,10)>.012:result.append([np.nan]*3);continue
        z=float(np.median(v));result.append([(x-intr['ppx'])/intr['fx']*z,(y-intr['ppy'])/intr['fy']*z,z])
    return np.array(result)

def fit(a,b):
    ca=a.mean(axis=0);cb=b.mean(axis=0);u,s,vt=np.linalg.svd((a-ca).T@(b-cb));rot=vt.T@u.T
    if np.linalg.det(rot)<0:vt[-1]*=-1;rot=vt.T@u.T
    return rot,cb-rot@ca

def robust(a,b):
    rng=np.random.default_rng(0);best=np.zeros(len(a),bool)
    for _ in range(60):
        ids=rng.choice(len(a),3,replace=False);rot,tr=fit(a[ids],b[ids]);good=np.linalg.norm(a@rot.T+tr-b,axis=1)<.004
        if good.sum()>best.sum():best=good
    if best.sum()<8:raise ValueError('Insufficient rigid inliers')
    rot,tr=fit(a[best],b[best]);res=np.linalg.norm(a[best]@rot.T+tr-b[best],axis=1)
    return rot,tr,best,float(np.sqrt(np.mean(res**2)))

def main():
    p=argparse.ArgumentParser();p.add_argument('capture',type=Path);p.add_argument('--output',type=Path,required=True);args=p.parse_args();meta=json.loads((args.capture/'metadata.json').read_text());frames=[json.loads(l) for l in (args.capture/'frames.jsonl').open()];intr=meta['intrinsics'];assert intr['width']==1280 and intr['height']==720 and max(abs(x) for x in intr['coeffs'])<1e-12
    first=cv2.imread(str(args.capture/frames[0]['rgb']));gray=cv2.cvtColor(first,cv2.COLOR_BGR2GRAY);mask=np.zeros(gray.shape,np.uint8)
    for x0,y0,x1,y1 in PATCHES:mask[y0:y1,x0:x1]=255
    uv=cv2.goodFeaturesToTrack(gray,maxCorners=100,qualityLevel=.02,minDistance=5,mask=mask).reshape(-1,2);refdepth=cv2.imread(str(args.capture/frames[0]['depth']),cv2.IMREAD_UNCHANGED);xyz=points3d(refdepth,uv,intr,meta['depth_scale']);good=np.isfinite(xyz).all(axis=1);uv=uv[good];xyz=xyz[good];refuv=uv.copy();assert len(uv)>=12
    overlay=first.copy()
    for x,y in uv:cv2.circle(overlay,(int(x),int(y)),3,(0,255,0),1)
    cv2.imwrite(str(args.output.with_suffix('.features.png')),overlay)
    centre=xyz.mean(axis=0);last=gray;trackuv=uv.reshape(-1,1,2).astype(np.float32);active=np.arange(len(uv));results=[]
    for row in frames:
        rgb=cv2.imread(str(args.capture/row['rgb']));g=cv2.cvtColor(rgb,cv2.COLOR_BGR2GRAY)
        nxt,status,err=cv2.calcOpticalFlowPyrLK(last,g,trackuv,None,winSize=(21,21),maxLevel=3);back,ok,_=cv2.calcOpticalFlowPyrLK(g,last,nxt,None,winSize=(21,21),maxLevel=3)
        good=(status[:,0]>0)&(ok[:,0]>0)&(np.linalg.norm(back[:,0]-trackuv[:,0],axis=1)<.8);active=active[good];trackuv=nxt[good];last=g
        depth=cv2.imread(str(args.capture/row['depth']),cv2.IMREAD_UNCHANGED);now=points3d(depth,trackuv[:,0],intr,meta['depth_scale']);valid=np.isfinite(now).all(axis=1)
        try:
            rot,tr,inliers,rms=robust(xyz[active[valid]],now[valid]);delta=rot@centre+tr-centre;angle=math.acos(float(np.clip((np.trace(rot)-1)/2,-1,1)))
            result={'valid':True,'centroid_camera_delta_mm':(delta*1000).tolist(),'rotation_deg':math.degrees(angle),'rigid_R':rot.tolist(),'rigid_t_m':tr.tolist(),'fit_RMS_mm':rms*1000,'inliers':int(inliers.sum()),'tracks':len(active),'mean_pixel_delta':(trackuv[:,0]-refuv[active]).mean(axis=0).tolist()}
        except ValueError as e:result={'valid':False,'reason':str(e),'tracks':len(active)}
        # Independently observe both visible jaw-end surface patches, no FK-based target.
        mids=[]
        for box in [PATCHES[1],PATCHES[2]]:
            x0,y0,x1,y1=box
            ids=(refuv[active,0]>=x0)&(refuv[active,0]<x1)&(refuv[active,1]>=y0)&(refuv[active,1]<y1)&valid
            refids=(refuv[:,0]>=x0)&(refuv[:,0]<x1)&(refuv[:,1]>=y0)&(refuv[:,1]<y1)
            mids.append((now[ids].mean(axis=0),xyz[active[ids]].mean(axis=0)) if ids.sum()>=2 else None)
        if all(x is not None for x in mids):
            result['jaw_patch_midpoint_camera_delta_mm']=((mids[0][0]+mids[1][0]-mids[0][1]-mids[1][1])*500).tolist()
        result['active_feature_indices']=active.tolist()
        result['tracked_pixels']=trackuv[:,0].tolist()
        results.append({**row,**result})
        if len(active)<8:break
    valid=[r for r in results if r['valid']];delta=np.array([r['centroid_camera_delta_mm'] for r in valid]);summary={'camera_only':True,'FK_used':False,'initial_features':len(xyz),'frames':len(results),'valid_frames':len(valid),'centroid_static_or_motion_span_mm':np.ptp(delta,axis=0).tolist() if len(delta) else None,'max_rotation_deg':max((r['rotation_deg'] for r in valid),default=None),'median_fit_RMS_mm':float(np.median([r['fit_RMS_mm'] for r in valid])) if valid else None,'max_centroid_displacement_mm':float(max(np.linalg.norm(delta,axis=1))) if len(delta) else None,'limitations':['Tracked gripper surface points and rigid centroid, not an independently calibrated TCP.','Depth surface bias and rigid-fit errors require stationary and static-background checks.','Camera-frame displacement only, legacy base extrinsics not assumed.']}
    with args.output.open('x') as f:json.dump({'summary':summary,'frames':results,'patches_px':PATCHES,'reference_features_px':refuv.tolist(),'reference_features_3D_m':xyz.tolist()},f,indent=2)
    print(json.dumps(summary,indent=2))

if __name__=='__main__':main()
