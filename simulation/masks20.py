"""Offline segmentation audit. Reference masks are only scored after proposal generation."""
import cv2, json, numpy as np, sys, hashlib, time
from pathlib import Path
from viewpoint10 import MetricView
from openarm_mcp.segment import segment
from bridge11 import Arm
from types import SimpleNamespace

ws=Path(sys.argv[1])
root=ws/'e2/simulation/runs'
def read(p):return json.loads(p.read_text())
def source(root,mode,k,i):
    p=root/read(root/(mode+'18f')/k/'run.json')['run']
    result=read(p/'events.json')['calls'][i]['result']
    sid=result['id']
    meta=read(p/(sid+'.json'))['source']
    image=cv2.imread(str(p/(meta['revision']+'.png')))
    return p,meta,image,cv2.imread(str(p/(sid+'.png')),0)>0,result['center_xy_m']

def annotated(rgb):
    # Same display annotation as Arm.observe. Segmentation uses the raw RGB.
    from PIL import Image,ImageDraw
    im=Image.fromarray(rgb)
    draw=ImageDraw.Draw(im)
    for tick in range(100,1000,100):
        j=round(im.width*tick/1000)
        for pt in [(j,9),(15,j)]:
            draw.text(pt,str(tick),anchor="mm",fill="white",stroke_width=1,stroke_fill="black")
    return np.asarray(im)[:,:,::-1]

def propose(v,box,seed,data_in):
    x,y,a,b=np.array(box)*384/1000
    w,h=a-x,b-y
    crops=[('full',x,y,a,b)]
    for name,i,j in [('center',.25,.25),('nw',0,0),('ne',.5,0),('sw',0,.5),('se',.5,.5)]:
        crops.append((name,x+i*w,y+j*h,x+(i+.5)*w,y+(j+.5)*h))
    for name,*bounds in crops:
        for pad in ([7,0,3] if name=='full' else [3]):
            roi=tuple(map(int,np.clip(np.rint(bounds)+[-pad,-pad,pad,pad],1,383)))
            cv2.setRNGSeed(seed)
            t=time.perf_counter()
            meta,instances=segment(v,'ROI',roi)
            data=dict(seed=seed,crop=name,pad=pad,roi=roi,instances=len(instances),seg_s=time.perf_counter()-t)
            if not instances:yield data,None
            for rank,(mask,features) in enumerate(instances,1):
                row=dict(data,rank=rank,pixels=features['pixels'],sha=hashlib.sha256(mask.tobytes()).hexdigest())
                try:
                    mock=SimpleNamespace(data=data_in,scene_inliers17=True,contact_section=True,
                        carry=None,items={},snap="live",run=None,
                        scene=SimpleNamespace(measure=lambda *args: (dict(id="roi",region=features),mask)))
                    Arm.measure(mock,"agentview","ROI",box,"live")
                    xy,z,opts=mock.items["roi"]
                    row.update(center=xy.tolist(),sections=len(opts))
                except ValueError as ex:row.update(error=str(ex))
                yield row,mask

for key,i,box in [('P7',1,[220,460,300,540]),('P8',1,[700,460,800,560]),('P8',9,[190,450,310,560])]:
    p,m,img,old,orig=source(root,'FF',key,i)
    for f in sorted(p.glob('*.npz')):
        with np.load(f,allow_pickle=False) as d:
            if 'agentview' in d and np.array_equal(annotated(d['agentview']),img) and np.allclose(d['agentview_T'],m['T_base_camera']):
                v=MetricView(d['agentview'],d['agentview_z'],d['agentview_T'],m['intrinsics'],m['snapshot_id'],'agentview','libero','world')
                data_in=dict(d)
                break
    else:raise RuntimeError('no aligned depth')
    proposals=[pair for seed in range(3) for pair in propose(v,box,seed,data_in)]
    ref,xy=(old,orig) if key=='P7' else (None,None)
    if i==9:
        _,_,frame,ref,xy=source(ws/'v19e/simulation/runs','EJ','P8',10)
        assert np.array_equal(frame,img)
    for row,mask in proposals:
        row.update(case=key+'-'+str(i),snapshot=m['snapshot_id'],depth=f.name,box=box)
        if mask is not None:
            row['original']=bool(np.array_equal(old,mask))
            if ref is not None:
                row['iou']=float((ref&mask).sum()/(ref|mask).sum())
                if 'center' in row:row['mm']=np.linalg.norm(xy-np.array(row['center']))*1000
        print(json.dumps(row))
