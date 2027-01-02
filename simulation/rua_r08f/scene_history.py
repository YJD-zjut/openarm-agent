"""Record optical changes independently of the motion-interrupt channel.

Bind calibrated RGB-D correspondences at exposure. Process saved PNGs with
StreamRUA after the action returns. The visual log has no access to control,
ground truth, physics, private contact channels, instructions or task IDs.
"""
from hashlib import sha256
from io import BytesIO
from time import monotonic_ns
import numpy as np
from PIL import Image
from .upstream.streamrua.perception import ObservationRing,SceneTableManager
from .target_track import ASSOCIATION_M


def detection(i,p,mask):
    y,x=mask
    return dict(label=str(i),center_xyz=p['top'],rgb=p['rgb'],
                mask_bbox_px=(int(x.min()),int(y.min()),int(x.max()),int(y.max())),
                provenance='rgbd_top',affordances=('observed',))


class History:
    def __init__(self,watch,frame,at,*,report_tracks=False):
        self.report_tracks=report_tracks
        self.source=watch.source
        self.start=at
        self.rows=[]
        self.add(frame,self.source,at,[detection(t.index,p,k) for p,t,k,_ in watch.anchors],[],[])

    def add(self,frame,key,t,items,moving,other):
        rgb=frame[0]
        self.rows.append(dict(key=key,t=t,sha=sha256(rgb.tobytes()).hexdigest(),
                              shape=rgb.shape,items=items,moving=moving,other=other))

    def observe(self,frame,record,now,masks):
        items=[detection(c['index'],now[c['current']],masks[c['current']])
               for c in record['candidates']]
        self.add(frame,record['evidence_id'],record['sim_s'],items,
                 record['co_moving'],record['other_changes'])

    def summarize(self,read):
        ring=ObservationRing()
        table=SceneTableManager()
        origins={}
        changes={}
        pending={}
        seen=set()
        for k,r in enumerate(self.rows):
            key=r['key']
            t=r['t']
            if key in seen or not key or not np.isfinite(t) or (k and t<=ring.newest().t):
                raise ValueError('inconsistent visual time or id')
            seen.add(key)
            png=read(key)
            with Image.open(BytesIO(png)) as img:
                if (img.size!=(r['shape'][1],r['shape'][0]) or
                        sha256(img.tobytes()).hexdigest()!=r['sha']):
                    raise ValueError('observation changed')
            f=ring.push(t=t,sim_step=round(t*1000),agentview_png=png,
                        width=r['shape'][1],height=r['shape'][0],rois=table.rois(),
                        meta=dict(evidence_id=key))
            snap,shifts=table.update_detections(r['items'],frame_seq=f.seq,t=f.t)
            fresh={v.label:v for v in snap.elements.values() if v.snapshot_seq==f.seq}
            if k==0:
                origins=fresh
                continue
            # The scene table retains missing entries. Never treat those as
            # measurements. Do not infer identity from its spatial merge alone.
            previous,pending=pending,{}
            if len(r['moving'])!=1:continue
            carrier=str(r['moving'][0][0])
            if not consistent(carrier,origins,fresh,r['items']):continue
            # Keep the original high-evidence (vacated depth) path intact.
            # The second route is only for post-action history. A smaller
            # displacement may not uncover half of the original surface.
            if self.report_tracks:
                for label,now in fresh.items():
                    if label==carrier or not consistent(label,origins,fresh,r['items']):continue
                    old=origins[label]
                    a=np.array(old.center_xyz)
                    b=np.array(now.center_xyz)
                    ref=now.ref
                    if (old.ref!=ref or ref in changes or
                            np.linalg.norm(b[:2]-a[:2])<=ASSOCIATION_M):
                        continue
                    prior=previous.get((carrier,ref))
                    if prior and np.linalg.norm(b-prior[0])<=ASSOCIATION_M:
                        changes[ref]=dict(source_index=int(label),
                            rgb_before=next(x['rgb'] for x in self.rows[0]['items'] if x['label']==label),
                            before_mm=mm(a),after_mm=mm(b),at_s=f.t,evidence_id=key,
                            basis='two consecutive measured top centers, not a confirmed object motion',
                            first_sample=dict(evidence_id=prior[1],at_s=prior[2],center_mm=mm(prior[0])))
                    elif ref in dict(shifts):
                        pending[(carrier,ref)]=(b,key,f.t)
            for i,_ in r['other']:
                label=str(i)
                if label==carrier or not consistent(label,origins,fresh,r['items']):continue
                old,now=origins[label],fresh[label]
                a=np.array(old.center_xyz)
                b=np.array(now.center_xyz)
                if np.linalg.norm(b[:2]-a[:2])<=ASSOCIATION_M:continue
                # Coalesce the same version, but retain distinct re-entries.
                # A changed frame alone may be self motion or a heartbeat.
                ref=now.ref
                if ref not in changes:
                    if ref not in dict(shifts) and old.ref==ref:continue
                    changes[ref]=dict(source_index=i,rgb_before=next(x['rgb'] for x in self.rows[0]['items']
                                      if x['label']==label),before_mm=mm(a))
                changes[ref].pop('basis',None)
                changes[ref].pop('first_sample',None)
                changes[ref].update(after_mm=mm(b),at_s=f.t,evidence_id=f.meta['evidence_id'])
        out=None
        if changes:
            out=dict(historical=True,camera='d415',anchor=self.source,anchor_s=self.start,
                     scope='Visible tops in Base before and during carry. One other surface followed the hand. '
                           'Matches are optical. Identity, cause and final positions unverified.',
                     changes=list(changes.values()))
        return out,dict(frames=len(seen),changed_frames=ring.changes,
                        versions=table.current().snapshot_id,tracks=len(changes))


def mm(point):
    return [round(1000*float(x),1) for x in point]


def consistent(label,origins,fresh,items):
    if label not in origins or label not in fresh or fresh[label].obj_id!=origins[label].obj_id:
        return False
    same=[x for x in items if x['label']==label]
    return len(same)==1 and tuple(same[0]['center_xyz'])==fresh[label].center_xyz


def read_png(path,source,key):
    # IDs come only from a bound capture, never from agent-generated paths.
    if not isinstance(key,str) or len(key)!=32 or any(z not in '0123456789abcdef' for z in key):
        raise ValueError('invalid archive id')
    p=path/(key+'d415.png') if key==source else path/'feedback'/key/'d415.png'
    return p.read_bytes()


def attach(runtime,cid,value):
    from .cell_view import exact
    attempt=value.get('attempt_id')
    if (not attempt or runtime.landing_attempt!=attempt or value.get('execution_unknown')
            or value.get('halted') is not False or 'carry' not in value.get('stages',())):
        return value
    w=runtime.watch
    original=runtime.receipts[cid]
    if (w.source!=original.get('observation_before') or w.history is None or
            not exact(original,{k:v for k,v in value.items() if not k.startswith('_')})):
        raise RuntimeError('unbound scene receipt')
    start=monotonic_ns()
    data,info=w.history.summarize(lambda key:read_png(runtime.sim.run,w.source,key))
    runtime.emit('scene_history',cid=cid,attempt=attempt,source=w.source,
                 elapsed_ns=monotonic_ns()-start,**info)
    if data is None:return value
    runtime.receipts[cid]=dict(original,scene_changes=data)
    return dict(value,scene_changes=data)
