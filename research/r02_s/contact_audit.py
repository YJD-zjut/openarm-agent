"""Monitor read-only original-record audit. No simulator, control, or model calls."""
import argparse, gzip, hashlib, json, math
from pathlib import Path

def dot(a,b): return sum(x*y for x,y in zip(a,b))
def sub(a,b): return [x-y for x,y in zip(a,b)]
def run(root):
    manifest=json.loads((root/'manifest.json').read_text())
    raw={}
    for name,meta in manifest.items():
        packed=(root/name).read_bytes()
        assert hashlib.sha256(packed).hexdigest()==meta['compressed_sha256'],name
        data=gzip.decompress(packed)
        assert hashlib.sha256(data).hexdigest()==meta['sha256'],name
        assert len(data)==meta['bytes'],name
        raw[(name.split('/')[0],meta['original'])]=data
    out={'verified_originals':len(raw),'cases':{}}
    for case in sorted({c for c,n in raw}):
        rows=[json.loads(l) for l in raw[case,'evaluation/a11.jsonl'].splitlines()]
        first=next(i for i,r in enumerate(rows) if r.get('error'))
        r=rows[first]; contacts=[]
        for pair in r['pairs']:
            g,h,a,b,dist,p,n,efc=pair
            if a not in (14,15,16,17) and b not in (14,15,16,17): continue
            if a not in (14,15,16,17): g,h,a,b,n=h,g,b,a,[-v for v in n]
            side=0 if a in (14,15) else 1
            pad=r['pads'][side];v=sub(r['pads'][1-side],pad)
            fraction=dot(sub(p,pad),v)/dot(v,v); normal=dot(n,v)
            assert all(math.isfinite(z) for z in [fraction,normal,dist,*p,*n])
            contacts.append(dict(geom=g,object_geom=h,body=a,object_body=b,world_point=p,oriented_normal=n,dist_m=dist,interpad_fraction=fraction,between_pads=0<fraction<1,normal_dot_m=normal,strict_normal_pass=normal>0,normal_cos=normal/math.sqrt(dot(v,v)),geom_whitelist=g in ((69,68) if side==0 else (72,71)),local_box='not reconstructed from substep pose',force='not recorded'))
        out['cases'][case]=dict(rows=len(rows),first_error_line=first+1,key=r['key'],index=r['index'],time=r['time'],action=r['action'],tcp=r['tcp'],error=r['error'],contacts=contacts,subsequent_records=len(rows)-first-1,last_time=rows[-1]['time'],last_facts=rows[-1]['facts'])
    # Pure algebraic negative controls; not claims about physical safety.
    assert not (0 < -0.18 < 1)
    assert not (-3e-18 > 0) and 1e-12 > 0
    out['algebra_controls']='outside-interpad rejects; strict-normal sign changes across zero; not physical validation'
    return out
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('root',type=Path)
    print(json.dumps(run(p.parse_args().root),indent=2))
