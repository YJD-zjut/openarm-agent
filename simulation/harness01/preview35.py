"""Panda contact-pose schematic. Never reads the physics trace or object names."""
import hashlib,itertools,json
import cv2
import numpy as np
from scipy.spatial.transform import Rotation
from PIL import Image
from .perception import digest

def binding(s,cam,key):
    d=s.data
    values=[s.snap,s.ops,cam,key,'panda11.grasp.v1']
    values.extend(digest(d[n]) for n in (cam,cam+'_T',cam+'_K',cam+'_z','eef','quat','jaw','steps','time'))
    values.extend(digest(v) for v in s.plans[key])
    return hashlib.sha256(json.dumps(values).encode()).hexdigest()

def project(d,cam,xyz):
    T=d[cam+'_T']
    p=(np.asarray(xyz)-T[:3,3])@T[:3,:3]
    if not np.isfinite(p).all() or np.any(p[...,2]<.001):raise ValueError('behind camera')
    q=p@d[cam+'_K'].T
    return q[...,:2]/q[...,2:]

def draw(d,cam,plan):
    x,q,_=plan
    r=Rotation.from_quat(q).as_matrix()
    raw=d[cam]
    overlay=raw.copy()
    corners=np.array(list(itertools.product([-1,1],repeat=3)))*[.008,.004,.008]
    pads=[]
    for sign in [-1,1]:
        offset=[0,sign*(.039+.0035),-.0036]
        pads.append(project(d,cam,x+(corners+offset)@r.T))
    hull=lambda a:cv2.convexHull(np.rint(a).astype(np.int32))
    slab=hull(np.vstack(pads))
    cv2.fillConvexPoly(overlay,slab,(255,200,30))
    overlay=cv2.addWeighted(raw,.82,overlay,.18,0)
    for sign,pad in zip([-1,1],pads):
        cv2.polylines(overlay,[hull(pad)],True,(255,147,0),2)
        a,b=np.rint(project(d,cam,x+np.array([[0,sign*.038,-.0036],[0,sign*.015,-.0036]])@r.T)).astype(int)
        cv2.arrowedLine(overlay,tuple(a),tuple(b),(255,147,0),1,tipLength=.35)
    path=project(d,cam,[x+[0,0,.085],x])
    a,b=np.rint(path).astype(int)
    if np.linalg.norm(a-b)>=4:cv2.arrowedLine(overlay,tuple(a),tuple(b),(255,40,190),2,tipLength=.22)
    cv2.drawMarker(overlay,tuple(b),(255,40,190),cv2.MARKER_CROSS,9,1)
    return overlay,dict(pads_px=np.array(pads).tolist(),approach_px=path.tolist(),
                        center_in_frame=bool(np.all((b>=0)&(b<384))))

def outline(image,mask):
    result=image.copy()
    contours,_=cv2.findContours(mask.astype('uint8'),cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
    cv2.drawContours(result,contours,-1,(20,255,255),1)
    return result

def render(s,cam,oid,key,mode):
    raw=s.data[cam]
    mask=np.asarray(Image.open(s.run/(oid+'.png')))>0
    y,x=np.where(mask)
    a,b,c,d=int(x.min()),int(y.min()),int(x.max()+1),int(y.max()+1)
    side=min(384,max(64,2*max(c-a,d-b)))
    u,v=np.clip([(a+c-side)//2,(b+d-side)//2],0,384-side).tolist()
    plan=s.plans[key]
    marked,info=draw(s.data,cam,plan)
    global_image=marked if mode in ('CP','CG') else raw
    local=raw
    if mode in ('CC','CP'):
        global_image=outline(global_image,mask)
        local=cv2.resize(outline(raw,mask)[v:v+side,u:u+side],(384,384),interpolation=cv2.INTER_LINEAR)
    info.update(crop_xywh=[u,v,side,side],mask=digest(mask),raw=digest(raw),
                center=plan[0].tolist(),quaternion=plan[1].tolist(),mode=mode)
    return (global_image,local),info
