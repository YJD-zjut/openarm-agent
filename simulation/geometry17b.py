"""Exploratory audit of raw mask vs robust visible centroid. No action dispatch."""
from stats17b import *
from PIL import Image
from skills11 import sections
from bridge11 import MetricView
def inspect(p):
    frames={}
    for f in sorted(p.glob('*.npz'),key=lambda f:int(f.stem)):
        with np.load(f) as d:
            for c in ('agentview','robot0_eye_in_hand'):
                if c in d:frames.setdefault((c,d[c].tobytes()),f)
    for file in sorted(p.glob('*.json')):
        if len(file.stem)!=32:continue
        m=read(file)
        if 'region' not in m:continue
        src=m['source']
        c=src['camera']
        sid=src['snapshot_id']
        rgb=np.asarray(Image.open(p/(sid+c+'.png')))
        f=next((f for (cam,raw),f in frames.items() if c==cam and np.array_equal(np.frombuffer(raw,'uint8').reshape(rgb.shape)[30:,30:],rgb[30:,30:])),None)
        if not f:continue
        with np.load(f) as d:
            v=MetricView(d[c],d[c+'_z'],d[c+'_T'],src['intrinsics'],sid,c,'libero','world')
        mask=np.array(Image.open(file.with_suffix('.png')))>0
        pts=v.xyz[mask & v.valid]
        ref=np.array(m['geometry']['visible_centroid_m'][:2])
        try:x,z,o=sections(pts,.078)
        except ValueError:continue
        trimmed=v.xyz[v.inliers(mask)[0]]
        try:y,h,b=sections(trimmed,.078)
        except ValueError:continue
        yield dict(id=file.stem,camera=c,query=m['query'],npz=f.name,raw_n=len(pts),kept=len(trimmed),raw_xy=x.tolist(),visible_xy=ref.tolist(),trim_xy=y.tolist(),raw_z=z,trim_z=h,raw_options=len(o),trim_options=len(b))
if __name__=='__main__':
    for g in sys.argv[1:]:
        result={}
        for row in lines(R/(g+'.audit.jsonl')):
            p=R/row['run']
            result[row['key']]=list(inspect(p))
        (R/(g+'.geometry.json')).write_text(json.dumps(result,indent=2))
