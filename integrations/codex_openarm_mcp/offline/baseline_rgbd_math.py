"""Pure math extracted unchanged from review_full_rgbd_lift_20261130.py.
No GPT backend import or robot I/O. Sealed baseline is untouched.
"""
import cv2
import numpy as np

def cloud(depth,meta,mask):
 y,x=np.nonzero(mask&np.isfinite(depth)&(depth>0));i=meta['intrinsics'];ray=np.c_[(x-i['ppx'])/i['fx'],(y-i['ppy'])/i['fy'],np.ones(len(x))];g=meta['depth_from_color'];scale=(depth[y,x]-g['z_translation_m'])/(ray@np.array(g['z_row']));return ray*scale[:,None],np.c_[x,y]


def plane(q):
 rng=np.random.default_rng(30);sample=q[rng.choice(len(q),min(len(q),5000),replace=False)];best=np.zeros(len(sample),bool)
 for _ in range(192):
  a=sample[rng.choice(len(sample),3,replace=False)];n=np.cross(a[1]-a[0],a[2]-a[0]);length=np.linalg.norm(n)
  if length<1e-10:continue
  n/=length;keep=abs((sample-a[0])@n)<.002
  if keep.sum()>best.sum():best=keep
 q=sample[best];c=q.mean(0);n=np.linalg.svd(q-c,full_matrices=False)[2][-1];n*=1 if n[2]<0 else -1
 return c,n,{'support_points':int(best.sum()),'sample_points':len(sample),'rms_mm':float(np.std((q-c)@n)*1000),'fit_rule':'RANSAC 2mm residual,192 samples; analytic filter only, not execution gate'}


def red_mask(im):
 hsv=cv2.cvtColor(im,cv2.COLOR_BGR2HSV);mask=(((hsv[:,:,0]<12)|(hsv[:,:,0]>170))&(hsv[:,:,1]>90)&(hsv[:,:,2]>45)).astype(np.uint8)
 count,lab,stats,_=cv2.connectedComponentsWithStats(mask)
 if count<2:return np.zeros(mask.shape,bool)
 return cv2.erode((lab==1+np.argmax(stats[1:,cv2.CC_STAT_AREA])).astype(np.uint8),np.ones((3,3),np.uint8)).astype(bool)


def percent(q):return np.percentile(q,[5,50,95],axis=0).tolist() if len(q) else None


