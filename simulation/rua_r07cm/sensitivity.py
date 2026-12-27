"""Y1 found different RGB-D hashes. Keep the mismatch and measure its extent."""
from pathlib import Path
from io import BytesIO
import json
import numpy as np

from .late_check import OUT, lines, sha, read


def original(run):
    folder=Path('runs')/run
    for row in lines(folder/'stream.jsonl'):
        content=(folder/'stream'/row['file']).read_bytes()
        assert 'sha256:'+sha(content)==row['evidence']
        with np.load(BytesIO(content),allow_pickle=False) as z:
            yield tuple(z[k] for k in ('rgb','z','K','T'))


def delta(a,b):
    r,s = [read(OUT.parent/'I01-R07CY1'/(i+'.json')) for i in (a,b)]
    for k in ('prefix_state_sha256','prefix_contacts_sha','spec'):
        assert r[k]==s[k]
    n=r['timing']['publications']
    assert n==s['timing']['publications']
    first=original(r['run'])
    second=original(s['run'])
    table=[]
    for step in range(1,n+1):
        p,q=next(first),next(second)
        assert np.array_equal(p[2],q[2]) and np.array_equal(p[3],q[3])
        rgb=abs(p[0].astype(int)-q[0].astype(int))
        z=abs(p[1]-q[1])
        x,y=r['pixel']
        assert [x,y]==s['pixel']
        sl=np.s_[16*(y//16):16*(y//16+1),16*(x//16):16*(x//16+1)]
        v,u=np.where(rgb.any(axis=2))
        table.append(dict(step=step,rgb_pixels=len(v),rgb_max=int(rgb.max()),mae=float(rgb.mean()),
            bbox=[int(u.min()),int(v.min()),int(u.max()),int(v.max())] if len(u) else None,
            focus_diff_rgb=int(rgb[sl].max()),depth_delta_m=float(z.max()),focus_depth_delta_m=float(z[sl].max()),
            depth_pixels=int((z!=0).sum())))
    same_scores=r['visual']['recomputed_local']==s['visual']['recomputed_local']
    same_full = r['physics_sha']==s['physics_sha']
    identical_pixels=r['visual']['signatures']==s['visual']['signatures']
    selected_pix=r['receipt']['selected_image_sha']==s['receipt']['selected_image_sha']
    summary=dict(a=a,b=b,measured_prefix_same=True,rgbd_identical=identical_pixels,selected_image_same=selected_pix,
        same_scores=same_scores,projection=[r['selected'],s['selected']],full_physics_equal=same_full,
        full_contacts_same=r['contacts_sha']==s['contacts_sha'],
        masks_equal=r['measured']==s['measured'],
        max={k:max(v[k] for v in table) for k in table[0] if k not in ('step','bbox')})
    print(a,b,summary['max'],same_scores,same_full,flush=True)
    return dict(summary=summary,detail=table)


def main():
    rec=[delta(a,b) for a,b in [('L1R','L2'),('L2','L3'),('L6','L5'),('L5','L4'),('L8','L9')]]
    (OUT/'deltas.json').write_text(json.dumps(rec,indent=2,allow_nan=False))


if __name__=='__main__':
    main()
