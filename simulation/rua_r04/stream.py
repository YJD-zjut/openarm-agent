"""R04-01/02. Optional local colour cue over existing metric observations.
No simulator access, target names, task state, collision permission or load truth.
"""
import hashlib
import time
from copy import deepcopy

import cv2
import numpy as np
from scipy.spatial.transform import Rotation


def digest(obs):
    return hashlib.sha256(obs.K.tobytes()+np.asarray(obs.view.source['T_base_camera'],dtype=float).tobytes()).hexdigest()


def cue(obs,pixel):
    if len(pixel)!=2 or any(type(i)!=int for i in pixel):
        raise ValueError('pixel')
    x,y=pixel
    obs.region([x,y,x+1,y+1])
    return cv2.cvtColor(obs.rgb[y:y+1,x:x+1],cv2.COLOR_RGB2HSV)[0,0].tolist()


def components(rgb,hsv):
    # Explicit diagnostic profile, not a universal segmentation/identity rule.
    h,s,v=hsv
    if s<48 or v<20:
        raise ValueError('weak_chroma_use_another_cue')
    image=cv2.cvtColor(rgb,cv2.COLOR_RGB2HSV)
    gap=np.abs(image[:,:,0].astype(int)-h)
    binary=(np.minimum(gap,180-gap)<=7)&(image[:,:,1]>=max(48,.60*s))&(image[:,:,2]>=20)
    count,label,stats,_=cv2.connectedComponentsWithStats(binary.astype('uint8'),connectivity=8)
    # Return rejected speckle count; no top-K or largest-blob ownership.
    ids=[i for i in range(1,count) if stats[i,4]>=16]
    return label,ids,count-1-len(ids)


class Stream:
    """One caller-defined RGB cue, independent evidence per camera. Single writer."""
    def __init__(self,memory,reference,seed,pixel,*,run,body_id=None,frame=None):
        if not run or not reference:raise ValueError("run/reference")
        self.run=run
        self.memory=memory
        self.reference=reference
        self.last_candidate={}
        if seed is None:
            if pixel is not None or not isinstance(body_id,str) or not body_id or not isinstance(frame,str) or not frame:
                raise ValueError('view subscription requires body and frame')
            self.seed=None
            self.hsv=None
            self.body=body_id
            self.frame=frame
        else:
            i=seed.identity
            if memory._observations.get((i.snapshot_id,i.camera)) is not seed:
                raise ValueError('unbound seed')
            self.seed=[i.snapshot_id,i.camera,pixel]
            self.hsv=None
            if pixel is not None:
                self.hsv=cue(seed,pixel)
                labels,ids,_=components(seed.rgb,self.hsv)
                if labels[pixel[1],pixel[0]] not in ids:raise ValueError('seed')
            self.body=memory.body(i.state_id)['measurement']['body_id']
            self.frame=i.frame
        self.log=[]
        self.latest={}
        self.receipts=[]

    def receipt(self,operation,status,at_s):
        if not np.isfinite(at_s) or not isinstance(status,str):
            raise ValueError('receipt')
        self.receipts.append(dict(operation=operation,status=status,time_s=float(at_s),
                                  received_ns=time.monotonic_ns(),source='execution'))
        # Receipt invalidates currentness, never erases evidence or changes permissions.
        for e in self.latest.values():
            if e['time_s']<=at_s:e['invalidated_by']=operation

    def ingest(self,obs,captured_ns,contacts=None,*,replay=False):
        now=time.monotonic_ns()
        i=obs.identity
        key=i.snapshot_id,i.camera
        if (self.memory._observations.get(key) is not obs or i.frame!=self.frame or
                type(captured_ns)!=int or captured_ns<=0 or (not replay and captured_ns>now)):
            raise ValueError('source_or_clock')
        b=self.memory.body(i.state_id)['measurement']
        if b['body_id']!=self.body:raise ValueError('body_changed')
        previous=self.latest.get(i.camera)
        if previous and (i.time_s<previous['time_s'] or captured_ns<=previous['captured_ns']):
            raise ValueError('late_observation')
        if any(e['snapshot_id']==i.snapshot_id and e['camera']==i.camera for e in self.log):
            raise ValueError('duplicate')
        label,ids,rejected=components(obs.rgb,self.hsv) if self.hsv is not None else (None,[],0)
        boxes=[cv2.boundingRect((label==j).astype('uint8')) for j in ids]
        event=dict(run=self.run,clock='archive' if replay else 'local_monotonic',reference=self.reference,seed=self.seed,revision=len(self.log)+1,
                   snapshot_id=i.snapshot_id,state_id=i.state_id,camera=i.camera,frame=i.frame,
                   body_id=self.body,time_s=i.time_s,captured_ns=captured_ns,received_ns=None if replay else now,
                   calibration_sha256=digest(obs),source=i.source,boxes_xywh=boxes,
                   rejected_small=rejected,visible_m=None,delta_m=None,relative_tcp_m=None,
                   contacts=contacts,load=None,identity='unverified',prior=None,invalidated_by=None,
                   tcp_m=b.get('tcp_m'),quat_xyzw=b.get('quat_xyzw',b.get('tool_body_quat_xyzw')),slides_m=b.get('finger_slides_m'))
        event['orientation_source']='tcp' if b.get('quat_xyzw') is not None else 'tool_body_or_missing'
        if self.hsv is None:event['status']='view_only'
        elif not ids:event['status']='not_visible'
        elif len(ids)>1:event['status']='ambiguous'
        else:
            mask=label==ids[0]
            event.update(selected=int(mask.sum()),valid=int((mask&obs.view.valid).sum()))
            if not event['valid']:event['status']='depth_unknown'
            else:
                rec=self.memory.record_region(self.reference+'/'+i.camera,i.snapshot_id,i.camera,mask)
                pos=rec['measurement']['position_m']
                event.update(status='candidate',visible_m=pos,extent_m=rec['measurement']['visible_extent_m'])
                if b.get('tcp_m') is not None:
                    event['relative_tcp_m']=(np.array(pos)-b['tcp_m']).tolist()
                if previous and previous['visible_m'] is not None:
                    event['delta_m']=(np.array(pos)-previous['visible_m']).tolist()
                elif i.camera in self.last_candidate:
                    event.update(identity='reappeared_unconfirmed',last_candidate_revision=self.last_candidate[i.camera])
                else:event['identity']='first_candidate'
                self.last_candidate[i.camera]=event['revision']
        event.update(inference='unknown',prediction_m=None,innovation_m=None)
        def bilateral(sample):
            return all((sample.get('contacts') or {}).get(k) is True for k in ('left','right'))
        if previous:
            event['prior']=previous['revision']
            # Competing predictions on a visible statistic. The sampled surface can change.
            if (previous['relative_tcp_m'] is not None and previous['invalidated_by'] is None
                    and bilateral(previous) and event['tcp_m'] is not None and i.time_s>previous['time_s']):
                predicted=np.array(previous['relative_tcp_m'])+event['tcp_m']
                event['prediction_m']=predicted.tolist()
                if previous['orientation_source']==event['orientation_source']=='tcp':
                    delta=Rotation.from_quat(event['quat_xyzw'])*Rotation.from_quat(previous['quat_xyzw']).inv()
                    rigid=delta.apply(previous['relative_tcp_m'])+event['tcp_m']
                    event.update(tcp_rigid_prediction_m=rigid.tolist(),tcp_change_rad=float(delta.magnitude()))
                    if bilateral(event) and event['visible_m'] is not None:
                        event['tcp_rigid_error_m']=float(np.linalg.norm(event['visible_m']-rigid))
                if not bilateral(event):
                    event['inference']='contact_evidence_lost'
                elif event['visible_m'] is not None:
                    err=np.array(event['visible_m'])-predicted
                    event.update(innovation_m=err.tolist(),inference='conditional',
                                 stationary_error_m=float(np.linalg.norm(event['delta_m'])),
                                 translating_error_m=float(np.linalg.norm(err)))
                else:event['inference']='appearance_unresolved'
            if previous['invalidated_by'] is not None:
                event['delta_m']=None
                if event['visible_m'] is not None and event['identity']!='first_candidate':
                    event['identity']='reacquire_after_execution'
        if self.receipts and (self.receipts[-1]['time_s']>i.time_s or
                (not replay and self.receipts[-1]['time_s']==i.time_s and
                 captured_ns<=self.receipts[-1]['received_ns'])):
            event['invalidated_by']=self.receipts[-1]['operation']
        event['processing_ns']=time.monotonic_ns()-now
        event['published_ns']=b.get('published_ns') if replay else time.monotonic_ns()
        self.log.append(event)
        self.latest[i.camera]=event
        return deepcopy(event)

    def read(self,time_s,after=0):
        if not np.isfinite(time_s) or type(after)!=int or not 0<=after<=len(self.log):
            raise ValueError('clock_or_cursor')
        events=[dict(deepcopy(e),historical=e['time_s']!=time_s or
                     e is not self.latest[e['camera']] or e['invalidated_by'] is not None)
                for e in self.log[after:]]
        return dict(events=events,cursor=len(self.log),receipts=deepcopy(self.receipts),
                    unknown=['hidden surface','semantic identity','load','support','future position'])
