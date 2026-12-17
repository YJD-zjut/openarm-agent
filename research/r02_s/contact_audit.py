"""Monitor read-only original-record audit. No simulator, control, or model calls."""
import argparse, gzip, hashlib, json, math
import xml.etree.ElementTree as ET
from pathlib import Path

def dot(a,b): return sum(x*y for x,y in zip(a,b))
def sub(a,b): return [x-y for x,y in zip(a,b)]
def mm(a,b): return [[dot(r,c) for c in zip(*b)] for r in a]
def qr(element):
    q=list(map(float,element.get('quat','1 0 0 0').split()))
    w,x,y,z=[v/math.sqrt(dot(q,q)) for v in q]
    return [[1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w)],
            [2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w)],
            [2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y)]]
def pad_geometry(xml):
    tree=ET.fromstring(xml)
    hand=tree.find(".//body[@name='gripper0_right_gripper']")
    site=hand.find("body[@name='gripper0_eef']/site[@name='gripper0_grip_site']")
    eef=hand.find("body[@name='gripper0_eef']")
    # Fixed orientation chain from logged TCP to each pad; slides affect position only.
    assert eef is not None and site is not None
    rsite=mm(qr(eef),qr(site)); result={}
    for side,name in enumerate(('leftfinger','rightfinger')):
        finger=hand.find("body[@name='gripper0_"+name+"']")
        assert finger.find('joint').get('type')=='slide'
        tip=finger.find('body'); geom=tip.find('geom')
        assert geom.get('type')=='box' and tip.find('joint') is None
        relative=mm(list(map(list,zip(*rsite))),mm(mm(qr(finger),qr(tip)),qr(geom)))
        result[(69,72)[side]]=(relative,list(map(float,geom.get('size').split())))
    return result

def run(root, original_j05=None):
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
    if original_j05:
        for (case,name),data in raw.items():
            old=json.loads((original_j05/case[-4:]/'files.json').read_text())
            assert hashlib.sha256(data).hexdigest()==old[name],(case,name)
        out['linked_to_frozen_J05_files_manifest']=True
    for case in sorted({c for c,n in raw}):
        rows=[json.loads(l) for l in raw[case,'evaluation/a11.jsonl'].splitlines()]
        pairs=[json.loads(l) for l in raw[case,'evaluation/pairs.jsonl'].splitlines()]
        assert len(pairs)==len(rows)
        seen=set(); timestamp_disagreements=[]
        for r,pairrow in zip(rows,pairs):
            ident=(tuple(r['key']),tuple(r['index']),r['terminal'])
            assert ident not in seen,ident
            seen.add(ident)
            assert pairrow[:3]==[r['key'],r['index'],r['terminal']]
            if pairrow[3]!=r['time']:
                timestamp_disagreements.append(dict(key=r['key'],index=r['index'],terminal=r['terminal'],pairs_time=pairrow[3],a11_time=r['time']))
            assert pairrow[4]==[[q[:2],q[2:4],q[4],q[7]] for q in r['pairs']]
        padmeta=pad_geometry(raw[case,'actual.xml'])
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
            local_box='mesh geom: not reconstructed'
            if g in padmeta:
                relative,size=padmeta[g]
                basis=[r['basis'][i:i+3] for i in (0,3,6)]
                world=mm(basis,relative)
                local=[dot(col,sub(p,pad)) for col in zip(*world)]
                margin=[half+abs(dist)/2+1e-10-abs(v) for half,v in zip(size,local)]
                local_box=dict(local_point_m=local,half_extent_m=size,margin_m=margin,passed=min(margin)>=0,source='original XML fixed orientation chain + actual substep TCP basis/pad center')
            contacts.append(dict(geom=g,object_geom=h,body=a,object_body=b,world_point=p,oriented_normal=n,dist_m=dist,interpad_fraction=fraction,between_pads=0<fraction<1,normal_dot_m=normal,strict_normal_pass=normal>0,normal_cos=normal/math.sqrt(dot(v,v)),geom_whitelist=g in ((69,68) if side==0 else (72,71)),local_box=local_box,force='not recorded'))
        out['cases'][case]=dict(rows=len(rows),pairs_identity_and_contact_match=True,timestamp_disagreements=timestamp_disagreements,first_error_line=first+1,key=r['key'],index=r['index'],time=r['time'],action=r['action'],tcp=r['tcp'],error=r['error'],contacts=contacts,subsequent_records=len(rows)-first-1,last_time=rows[-1]['time'],last_facts=rows[-1]['facts'])
    # Pure algebraic negative controls; not claims about physical safety.
    assert not (0 < -0.18 < 1)
    assert not (-3e-18 > 0) and 1e-12 > 0
    out['algebra_controls']='outside-interpad rejects; strict-normal sign changes across zero; not physical validation'
    return out
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('root',type=Path);p.add_argument('--original-j05',type=Path)
    args=p.parse_args();print(json.dumps(run(args.root,args.original_j05),indent=2))
