"""Text or Agent-selected ROI. Scores describe a model response, never physical truth."""
import base64
import json
import subprocess
import time

import cv2
import numpy as np
from .contracts import segmentation_process


def segment(view, description, roi=None, threshold=.5):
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
        raw = json.dumps(description).encode()+b'\n'+cv2.imencode('.png',view.image)[1].tobytes()
        try:
            with segmentation_process() as argv:
                result = subprocess.run(argv,input=raw,capture_output=True,timeout=60,check=False)
        except (OSError,subprocess.TimeoutExpired) as error:
            raise ValueError('clipseg_unavailable_or_timeout') from error
        if result.returncode:
            raise ValueError('clipseg_worker_failed_check_environment_and_weights')
        header,data = result.stdout.split(b'\n',1)
        probs = np.frombuffer(data,'<f4').reshape(h,w)
        if not np.isfinite(probs).all():
            raise ValueError('invalid_segmentation')
        foreground = (probs>=threshold).astype(np.uint8)
        info = dict(backend='CLIPSeg',threshold=threshold,**json.loads(header))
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
