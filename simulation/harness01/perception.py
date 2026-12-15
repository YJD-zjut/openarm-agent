"""Read-only sensor evidence. A proposal never grants a motion capability."""
import hashlib
import json
import time
import numpy as np
from viewpoint10 import segment


def digest(a):
    a = np.ascontiguousarray(a)
    return hashlib.sha256(str((a.dtype, a.shape)).encode()+a.tobytes()).hexdigest()


def query(view, text, box=None, *, depth_floor=None, predict=None):
    if depth_floor is not None and predict is not None:
        raise ValueError("ambiguous source")
    h,w = view.depth.shape
    roi = None
    if box is not None:
        a,b,c,d = np.rint(np.array(box)*[w,h,w,h]/1000).astype(int).tolist()
        roi = (max(1,a-7),max(1,b-7),min(w-1,c+7),min(h-1,d+7))
    if depth_floor is not None:
        if not roi or not np.isfinite(depth_floor):
            raise ValueError("missing region or support")
        x,y,r,b = roi
        scores = np.zeros((h,w),np.float32)
        scores[y:b,x:r] = view.valid[y:b,x:r] & (view.xyz[y:b,x:r,2]>depth_floor+.008)
        meta,parts = segment(view,text,prediction=(scores,{}))
        meta.update(backend="depth",floor=depth_floor,margin=.008)
    elif predict is not None:
        if box is not None:
            raise ValueError("text only")
        scores,info = predict(view.image[:,:,::-1].copy(),text)
        if scores.shape!=(h,w) or not np.isfinite(scores).all() or scores.min()<0 or scores.max()>1:
            raise ValueError("invalid probabilities")
        meta,parts = segment(view,text,prediction=(scores,info))
    else:
        if roi is None:
            raise ValueError("missing box")
        meta,parts = segment(view,text,roi)
    return meta,parts


class Evidence:
    def __init__(self, scene, ledger):
        self.scene,self.ledger = scene,ledger
        self.keys = {}

    def measure(self, view, query_text, box, folder):
        if view.source['snapshot_id'] != self.snapshot:
            raise ValueError('stale frame')
        key = (view.source['revision'],query_text,tuple(box))
        h = (digest(view.image),digest(view.depth),json.dumps(view.source,sort_keys=True))
        if key in self.keys:
            saved,ref = self.keys[key]
            if h!=saved or key not in self.scene.cache:
                raise ValueError('invalid evidence binding')
            self.ledger.emit('reuse',ref=ref,new_observation=False)
            return self.scene.cache[key]
        if key in self.scene.cache:
            raise ValueError('untracked cache entry')
        def locate(text,rect):
            meta,parts=query(view,text,rect)
            records=[]
            for i,(mask,features) in enumerate(parts):
                token=f'{self.ledger.seq+1}-{i}'
                np.save(folder/(token+'.mask.npy'),mask)
                pts=view.xyz[mask & view.valid]
                records.append(dict(local=token,mask=digest(mask),features=features,
                                    median=np.median(pts,axis=0).tolist() if len(pts) else None))
            self.ledger.emit('regions',observation=self.ledger.obs,source=view.source,
                             bgr=h[0],depth=h[1],box=rect,query=text,meta=meta,
                             candidates=records,assigned=0 if records else None,identity='unverified')
            if not parts:
                raise ValueError('empty_segmentation')
            mask,features=parts[0]
            return dict(source=view.source,query=text,segmentation=meta,region=features,
                        geometry=view.geometry(mask)),mask
        original=view.locate
        view.locate=locate
        try:
            row,mask=self.scene.measure(view,query_text,box,folder)
        finally:
            view.locate=original
        ref=self.ledger.emit('binding',object_id=row['id'],mask=digest(mask),
                             observation=self.ledger.obs,at=time.monotonic_ns())
        self.keys[key]=(h,ref)
        return row,mask
