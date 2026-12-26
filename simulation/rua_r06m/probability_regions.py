"""Optional source-bound CLIPSeg regions. All labels remain queryable.

Reuse the existing professional predict() and RGB-D Observation. Materialize
one requested mask at a time instead of silently keeping the largest 32.
Labels are connected probability regions, never verified object identities.
"""
from hashlib import sha256
import json

import cv2
import numpy as np

from openarm_mcp.segment import predict
from rua_perception.observation import Observation


def binding(obs):
    h=sha256(json.dumps(obs.provenance(),sort_keys=True,allow_nan=False).encode())
    for array in (obs.rgb,obs.view.depth,obs.K,np.asarray(obs.view.source['T_base_camera'])):
        a=np.asarray(array)
        h.update(str((a.shape,a.dtype.str)).encode());h.update(a.tobytes())
    return h.hexdigest()


def _derived(obs):
    # These are mutable cached values actually consumed by model/geometry APIs.
    # Keep the original raw-source binding stable for prior valid records.
    fields=('source','frame','camera','snapshot_id','revision','T_base_camera','units','intrinsics')
    h=sha256(json.dumps({k:obs.view.source.get(k) for k in fields},sort_keys=True,allow_nan=False,
                       default=lambda x:x.item()).encode())
    for value in (obs.view.image,obs.view.valid,obs.view.xyz):
        a=np.asarray(value)
        h.update(str((a.shape,a.dtype.str)).encode());h.update(a.tobytes())
    return h.hexdigest()


def _coherent(obs):
    if not isinstance(obs,Observation):raise ValueError('Observation required')
    restored=Observation(obs.identity,obs.rgb,obs.view.depth,obs.K,
                         np.asarray(obs.view.source['T_base_camera']),obs.body)
    for key,value in restored.view.source.items():
        if obs.view.source.get(key)!=value:raise ValueError('derived calibration changed')
    for name in ('image','valid','xyz'):
        if not np.array_equal(getattr(obs.view,name),getattr(restored.view,name),equal_nan=True):
            raise ValueError('derived '+name+' does not match captured source')
    return _derived(obs)


class ProbabilityRegions:
    def __init__(self,obs,probability,description,metadata,*,threshold=.5):
        p=np.asarray(probability)
        if (p.shape!=obs.view.depth.shape or not np.isfinite(p).all() or
                np.any(p<0) or np.any(p>1) or type(threshold) not in (int,float) or
                not 0<threshold<1 or not isinstance(description,str) or not description.strip()):
            raise ValueError('invalid probability map or query')
        self._derived_source=_coherent(obs)
        self.obs=obs
        self.probability=p.copy()
        self.description=description
        self.metadata=dict(metadata)
        self.threshold=float(threshold)
        self.source_binding=binding(obs)
        self.identity=sha256((self.source_binding+description+str(self.threshold)).encode()+p.tobytes()).hexdigest()
        self.count,self.labels,self.stats,_=cv2.connectedComponentsWithStats((p>=threshold).astype('uint8'),connectivity=8)
        self.count-=1
        # Sums indexed by labels avoid allocating one full-frame mask per region.
        self.responses=np.bincount(self.labels.ravel(),weights=p.ravel(),minlength=self.count+1)
        self.depth_counts=np.bincount(self.labels.ravel(),weights=obs.view.valid.ravel(),minlength=self.count+1)
        # Prevent ordinary in-place edits from invalidating cached masks/statistics.
        for value in (self.probability,self.labels,self.stats,self.responses,self.depth_counts):
            value.setflags(write=False)

    def verify(self):
        if binding(self.obs)!=self.source_binding or _derived(self.obs)!=self._derived_source:
            raise ValueError('source changed')

    def page(self,*,after=0,limit=None,min_pixels=1):
        self.verify()
        if (type(after) is not int or not 0<=after<=self.count or
                type(min_pixels) is not int or min_pixels<1 or
                (limit is not None and (type(limit) is not int or limit<1))):
            raise ValueError('invalid page')
        eligible=[i for i in range(after+1,self.count+1) if self.stats[i,4]>=min_pixels]
        chosen=eligible if limit is None else eligible[:limit]
        data=[]
        for i in chosen:
            x,y,w,h,area=map(int,self.stats[i])
            data.append(dict(region_id=self.identity+':'+str(i),label=i,bbox_xyxy=[x,y,x+w,y+h],pixels=area,
                mean_mask_response=float(self.responses[i]/area),valid_depth_pixels=int(self.depth_counts[i]),
                semantic_object_id=None))
        more=len(chosen)<len(eligible)
        return dict(source=self.obs.provenance(),binding=self.source_binding,description=self.description,
            backend=dict(self.metadata),threshold=self.threshold,total_components=self.count,
            min_pixels=min_pixels,eligible_after_cursor=len(eligible),returned=len(data),
            regions=data,next_after=chosen[-1] if more else None,
            currentness='Captured evidence only; requires an independently known current state to compare.',
            caveat='Connected model-response regions may merge objects or split one object; scores are uncalibrated. No object, grasp or action authorization.')

    def mask(self,region_id):
        self.verify()
        if not isinstance(region_id,str) or not region_id.startswith(self.identity+':'):
            raise ValueError('foreign region')
        tail=region_id[len(self.identity)+1:]
        if not tail.isdecimal() or str(int(tail))!=tail or not 1<=int(tail)<=self.count:
            raise ValueError('unknown region')
        return self.labels==int(tail)

    def geometry(self,region_id,*,current_state_id=None):
        return self.obs.geometry(self.mask(region_id),current_state_id)


def segment_observation(obs,description,*,threshold=.5,predictor=None):
    """One professional-model query on actual captured pixels, no new exposure."""
    derived=_coherent(obs)
    original=binding(obs)
    probability,metadata=(predict if predictor is None else predictor)(obs.view,[description])[0]
    if binding(obs)!=original or _derived(obs)!=derived:
        raise ValueError('source changed during inference')
    return ProbabilityRegions(obs,probability,description,metadata,threshold=threshold)
