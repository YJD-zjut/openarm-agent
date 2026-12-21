"""Identity-bound RGB-D access, reusing existing MetricView geometry."""
from dataclasses import dataclass
import copy
import numpy as np
from viewpoint10 import MetricView

@dataclass(frozen=True)
class Identity:
    snapshot_id:str
    state_id:str
    camera:str
    time_s:float
    frame:str
    source:str

class Observation:
    def __init__(self,identity,rgb,depth,K,T,body):
        if not isinstance(identity,Identity) or not all(isinstance(v,str) and v for v in (identity.snapshot_id,identity.state_id,identity.camera,identity.frame,identity.source)):
            raise ValueError('observation_identity')
        if not np.isfinite(identity.time_s):raise ValueError('observation_time')
        rgb=np.array(rgb,copy=True);depth=np.array(depth,copy=True);K=np.array(K,copy=True);T=np.array(T,copy=True)
        if K.shape!=(3,3) or T.shape!=(4,4) or not np.isfinite(K).all() or not np.isfinite(T).all() or min(K[0,0],K[1,1])<=0:
            raise ValueError('calibration')
        if not np.allclose(T[3],[0,0,0,1]) or not np.allclose(T[:3,:3].T@T[:3,:3],np.eye(3)) or np.linalg.det(T[:3,:3])<=0:raise ValueError('rigid_transform')
        if body.get('state_id')!=identity.state_id or body.get('time_s')!=identity.time_s:raise ValueError('body_pairing')
        self.identity=identity;self.body=copy.deepcopy(body);self.K=K;self.rgb=rgb
        self.view=MetricView(rgb,depth,T,dict(fx=K[0,0],fy=K[1,1],ppx=K[0,2]+.5,ppy=K[1,2]+.5),identity.snapshot_id,identity.camera,identity.source,identity.frame)
    def provenance(self,current_state_id=None):
        return dict(**self.identity.__dict__,units='m',historical=None if current_state_id is None else current_state_id!=self.identity.state_id,body=copy.deepcopy(self.body))
    def region(self,box,current_state_id=None):
        if len(box)!=4 or any(type(v) is not int for v in box):raise ValueError('pixel_box')
        x0,y0,x1,y1=box;h,w=self.view.depth.shape
        if not 0<=x0<x1<=w or not 0<=y0<y1<=h:raise ValueError('pixel_box')
        K=self.K.copy();K[0,2]-=x0;K[1,2]-=y0
        return dict(source=self.provenance(current_state_id),source_box=list(box),rgb=self.rgb[y0:y1,x0:x1].copy(),depth_m=self.view.depth[y0:y1,x0:x1].copy(),valid=self.view.valid[y0:y1,x0:x1].copy(),K=K,new_information=False,sampling='native pixels, no upscaling or new capture')
    def geometry(self,mask,current_state_id=None):
        mask=np.asarray(mask)
        if mask.dtype!=bool or mask.shape!=self.view.depth.shape or not mask.any():raise ValueError('mask')
        return dict(source=self.provenance(current_state_id),geometry=self.view.geometry(mask),meaning='visible masked surface; not a grasp center or full object')

    def segment_region(self,box,description="unspecified foreground",current_state_id=None):
        # Existing mature GrabCut backend: ROI selection belongs to the caller.
        from openarm_mcp.segment import segment
        self.region(box,current_state_id)
        info,instances=segment(self.view,description,roi=tuple(box))
        return dict(source=self.provenance(current_state_id),backend=info,
                    instances=[dict(mask=mask,features=features) for mask,features in instances],
                    uncertainty="ROI foreground segmentation, not semantic identity verification")

    def region_evidence(self,box,current_state_id=None,*,measure_mask=None):
        """Expose mask-to-measurement linkage; never assign semantic object identity."""
        import hashlib
        import cv2
        seg=self.segment_region(box,current_state_id=current_state_id)
        annotated=self.region(box,current_state_id)['rgb'];x0,y0,_,_=box
        regions=[]
        for index,inst in enumerate(seg['instances'],1):
            mask=inst['mask'];key=hashlib.sha256((self.identity.snapshot_id+self.identity.camera).encode()+mask.tobytes()).hexdigest()
            contours,_=cv2.findContours(mask[y0:box[3],x0:box[2]].astype(np.uint8),cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
            cv2.drawContours(annotated,contours,-1,(255,255,255),1)
            if contours:
                point=tuple(contours[0][0,0].tolist());cv2.putText(annotated,'R'+str(index),point,cv2.FONT_HERSHEY_SIMPLEX,.45,(255,255,255),1)
            item=dict(region_id=key,display_label='R'+str(index),semantic_object_id=None,coordinate_frame=self.identity.frame,units='m',features=inst['features'],uncertainty='Unverified foreground mask; may include background, robot or multiple objects.')
            try:item['visible_geometry']=self.geometry(mask,current_state_id)['geometry']
            except ValueError as e:item['geometry_error']=str(e)
            if measure_mask is not None:
                item["measurement"]=measure_mask(self,mask.copy())
            regions.append(item)
        return dict(source=seg['source'],backend=seg['backend'],regions=regions,region_overlay_rgb=annotated,overlay_meaning='R labels link measured masks to geometry only, not object identities; native ROI, no new capture')

    def project_evidence(self,source,points_m):
        """Project same-state visible points; nominal coverage is not visibility."""
        i,j=self.identity,source.identity
        if (i.state_id,i.frame,i.time_s)!=(j.state_id,j.frame,j.time_s):
            raise ValueError('unmatched_camera_state')
        pts=np.asarray(points_m,dtype=float)
        if pts.ndim!=2 or pts.shape[1]!=3 or not pts.size or not np.isfinite(pts).all():
            raise ValueError('points_m')
        T=np.array(self.view.source['T_base_camera'])
        local=(pts-T[:3,3])@T[:3,:3]
        h,w=self.view.depth.shape
        rows=[]
        for p in local:
            z=float(p[2])
            row=dict(z_m=z,uv_px=None,in_frame=False,depth_m=None,depth_minus_expected_m=None)
            if z>0:
                u,v=(self.K@p)[:2]/z
                row['uv_px']=[float(u),float(v)]
                if -.5<=u<w-.5 and -.5<=v<h-.5:
                    row['in_frame']=True
                    ix,iy=int(np.floor(u+.5)),int(np.floor(v+.5))
                    if self.view.valid[iy,ix]:
                        depth=float(self.view.depth[iy,ix])
                        row.update(depth_m=depth,depth_minus_expected_m=depth-z)
            rows.append(row)
        return dict(source=source.provenance(),destination=self.provenance(),points=rows,
                    uncertainty='pinhole projection; nearest depth may be occluder or different surface, no identity verdict')
