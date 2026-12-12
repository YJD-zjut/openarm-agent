"""Text or Agent-selected ROI. Scores describe a model response, never physical truth."""
import base64
import json
import subprocess
import time

import cv2
import numpy as np
from .contracts import segmentation_process


def segment(view, description, roi=None, threshold=.5, *, prediction=None):
    start = time.perf_counter()
    h,w = view.valid.shape
    if roi is not None:
        x,y,r,b = roi
        if not 0<=x<r<=w or not 0<=y<b<=h or (b-y)*(r-x)>=h*w:
            raise ValueError('invalid_xyxy_roi')
        labels = np.zeros((h,w),np.uint8)
        cv2.grabCut(view.image, labels, (x,y,r-x,b-y), None, None, 4, cv2.GC_INIT_WITH_RECT)
        foreground = labels % 2
        info = dict(backend='GrabCut', semantic_source='Agent ROI, no text verification')
        probs = None
    else:
        probs,metadata = prediction if prediction is not None else predict(view,[description])[0]
        foreground = (probs>=threshold).astype(np.uint8)
        info = dict(backend='CLIPSeg',threshold=threshold,**metadata)
    n,labels,stats,_ = cv2.connectedComponentsWithStats(foreground)
    # Bound full-frame allocations even on highly fragmented predictions.
    eligible = np.flatnonzero(stats[1:,4] >= 20) + 1
    masks = []
    for i in eligible[np.argsort(-stats[eligible,4], kind="stable")[:32]]:
        x,y,dx,dy,size = map(int,stats[i])
        mask = labels==i
        masks.append((mask,dict(bbox_xyxy=[x,y,x+dx,y+dy], pixels=size,
            mean_mask_response=float(probs[mask].mean()) if probs is not None else None)))
    info.update(description=description,elapsed_s=time.perf_counter()-start,instances=len(eligible),
                caveat='Connected components may merge touching objects or split one object. Uncalibrated scores.')
    return info,masks


def png_mask(mask):
    return base64.b64encode(cv2.imencode('.png',mask.astype(np.uint8)*255)[1]).decode()



def predict(view,queries):
    h,w = view.valid.shape
    if not 1<=len(queries)<=4 or any(not isinstance(q,str) or not 0<len(q.strip())<=160 for q in queries):
        raise ValueError('invalid_queries')
    start = time.perf_counter()
    raw = json.dumps(queries).encode()+b'\n'+cv2.imencode('.png',view.image)[1].tobytes()
    try:
        with segmentation_process() as argv:
            result = subprocess.run(argv,input=raw,capture_output=True,timeout=60,check=False)
    except (OSError,subprocess.TimeoutExpired) as error:
        raise ValueError('clipseg_unavailable_or_timeout') from error
    if result.returncode:
        raise ValueError('clipseg_worker_failed_check_environment_and_weights')
    header,data = result.stdout.split(b'\n',1)
    probs = np.frombuffer(data,'<f4').reshape(len(queries),h,w)
    if not np.isfinite(probs).all():
        raise ValueError('invalid_segmentation')
    metadata = json.loads(header)
    if metadata['query_count'] != len(queries):
        raise ValueError('segmentation_count_mismatch')
    metadata['worker_total_s'] = time.perf_counter()-start
    return [(prob,metadata) for prob in probs]
