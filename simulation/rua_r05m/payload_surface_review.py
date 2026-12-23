"""All SAM candidate visible surfaces, using existing metric decoder; no object truth."""
import hashlib
import json
import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from viewpoint10 import MetricView


def overlap(a, b, delta):
    """Intersect six scalar slab inequalities; visible bounds are not solids."""
    lo,hi=a.min(0),a.max(0)
    otherlo,otherhi=b.min(0),b.max(0)
    lower,upper=0.,1.
    for axis in range(3):
        # lo + t*v <= otherhi and hi + t*v >= otherlo
        for coefficient,right in ((delta[axis],otherhi[axis]-lo[axis]),
                                  (-delta[axis],hi[axis]-otherlo[axis])):
            if coefficient>0:upper=min(upper,float(right/coefficient))
            elif coefficient<0:lower=max(lower,float(right/coefficient))
            elif right<0:return None
    return [lower,upper] if lower<=upper else None


def main(inputs, results):
    inputs,results,out=Path(inputs),Path(results)/'raw/output',Path(os.environ['R04_OUTPUT'])
    manifest=json.loads((inputs/'sam-manifest.json').read_bytes())
    with np.load(inputs/'r05-frame-225.npz',allow_pickle=False) as z:packet=dict(z)
    rows=[]
    for case in manifest['cases']:
        camera=case['id'];image=inputs/case['image'];rgb=np.asarray(Image.open(image).convert('RGB'))
        assert np.array_equal(rgb,packet[camera]) and hashlib.sha256(image.read_bytes()).hexdigest()==case['image_sha256']
        k=packet[camera+'_K'];z=packet[camera+'_z']
        view=MetricView(rgb,z,packet[camera+'_T'],dict(fx=k[0,0],fy=k[1,1],ppx=k[0,2]+.5,ppy=k[1,2]+.5),
            'R05D143-225',camera,'original LIBERO RGBD','world')
        candidates=[];surfaces=[];filtered_surfaces=[]
        for qi,query in enumerate(case['queries']):
            prefix=results/f'{camera}-{qi}';meta=json.loads(prefix.with_suffix('.json').read_bytes())
            assert meta['image_sha256']==case['image_sha256'] and meta['source']==case['source'] and meta['query']==query
            with np.load(prefix.with_suffix('.npz'),allow_pickle=False) as f:masks=f['masks']
            assert masks.dtype==bool and masks.shape==(meta['instances'],*z.shape)
            assert hashlib.sha256(masks.tobytes()).hexdigest()==meta['mask_array_sha256']
            points=[];filtered_points=[]
            for index,mask in enumerate(masks):
                selected=view.xyz[mask & view.valid]
                selected=selected[np.isfinite(selected).all(1)]
                points.append(selected)
                row=dict(query=query,index=index,score=meta['scores'][index],mask_pixels=int(mask.sum()),
                    finite_positive_depth_points=len(selected),unfiltered_visible_bounds_m=[selected.min(0).tolist(),selected.max(0).tolist()] if len(selected) else None)
                try:
                    row['existing_view_geometry']=view.geometry(mask)
                    kept,_=view.inliers(mask)
                    filtered_points.append(view.xyz[kept])
                except ValueError as exc:
                    row['existing_view_geometry_error']=str(exc)
                    filtered_points.append(np.empty((0,3)))
                # Derived overlay only. Original RGB and unannotated masks stay untouched.
                overlay=rgb.copy();overlay[mask]=(rgb[mask]*.55+np.array([255,30,30])*.45).astype(np.uint8)
                im=Image.fromarray(overlay);draw=ImageDraw.Draw(im)
                draw.rectangle((0,0,383,17),fill='black');draw.text((3,3),f'{query} candidate {index}, score {row["score"]:.3f}',fill='white')
                path=out/f'{camera}-{qi}-{index}-overlay.png';im.save(path)
                row['derived_overlay']=path.name;candidates.append(row)
            surfaces.append(points)
            filtered_surfaces.append(filtered_points)
        delta=np.array([.1006,.002,.02])-packet['eef']
        pairs=[]
        for i,a in enumerate(surfaces[0]):
            for j,b in enumerate(surfaces[1]):
                pairs.append(dict(blue_candidate=i,yellow_candidate=j,
                    assumed_visible_AABB_overlap_interval=overlap(a,b,delta) if len(a) and len(b) else None,
                    valid_depth_points=[len(a),len(b)],
                    existing_inlier_filtered_visible_AABB_overlap_interval=overlap(filtered_surfaces[0][i],filtered_surfaces[1][j],delta)
                        if len(filtered_surfaces[0][i]) and len(filtered_surfaces[1][j]) else None,
                    existing_inlier_filtered_point_counts=[len(filtered_surfaces[0][i]),len(filtered_surfaces[1][j])]))
        rows.append(dict(camera=camera,source=case['source'],instances=[len(x) for x in surfaces],
            all_candidates=candidates,all_candidate_pairs=pairs,assumed_delta_world_m=delta.tolist()))
    result=dict(contributor='Monitor',source_preparer='Scientist',rows=rows,
        metric_decoder='Existing viewpoint10.MetricView and scene_geometry.View.geometry; original K/T, source half-pixel convention preserved.',
        segmentation_forward_passes=0,language_requests=0,physical_integrations=0,
        scope='All unselected candidates; visible RGBD bounds and conditional pure-translation slab overlap only. '
              'Neither high score nor finite geometry proves physical identity, complete volume, slip-free load, '
              'collision or clearance. Original unknown world is not resumed; no automatic choice or online tool change.')
    (out/'audit.json').write_text(json.dumps(result,indent=2));print('all returned candidate surfaces and unselected pair intervals retained; no truth/authority inferred')


if __name__=='__main__':
    import sys
    main(*sys.argv[1:])
