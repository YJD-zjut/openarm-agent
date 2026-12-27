"""Recompute only the new C claims on already reviewed data.

No call to visible_region, original scorer or controller. Body IDs and
dimensions are available only to this post-exit comparison.
"""
import json
from xml.etree import ElementTree as ET

import cv2
import numpy as np
from scipy.spatial.transform import Rotation

from rua_r07bm.cross import B,ledger,rows,OUT,save,exposure,one
from .panda_region import ranges,subset


def corners(tag):
    run,raw,manifest,reg,ev,events=ledger(tag,B/tag)
    previous=json.loads((OUT.parent/'I01-R07BX1'/(tag+'.json')).read_bytes())
    assert previous['run']==run and previous['archive']==manifest
    observations={e['snapshot_id']:e for e in ev['sample']}
    ids={r['call']:r for r in previous['surfaces']}
    facts=[]
    for e in ev['receipt']:
        cid=e.get('call_id')
        if cid not in ids:continue
        r=e['result']
        q=r['query']
        x,y=q['x'],q['y']
        camera=q['camera']
        assert q==ids[cid]['query'] and 'visible_region' not in r
        sample=exposure(raw,observations[q['snapshot_id']])
        target=ids[cid]['target']
        top=ids[cid]['point'][2]+target['top_minus_point_mm']/1000
        actual=dict(id=cid,turn=ids[cid]['request'],camera=camera,tag=tag,
                  point_mm=-target['top_minus_point_mm'],signed_face_residuals_mm=target['signed_face_residuals_mm'])
        h,s,v=map(int,cv2.cvtColor(sample[camera],cv2.COLOR_RGB2HSV)[y,x])
        if s<48 or v<20:
            actual['unsupported']='weak chroma'
        else:
            result=ranges(sample,q)
            inner=result['inner_world_min_max_m']
            actual.update(bounds=result,all_mm=1000*(result['world_xyz_max_m'][2]-top),
                inner_mm=1000*(inner[1][2]-top) if inner is not None else None)
        print(tag,actual['turn'],camera,
           [round(actual[k],2) if actual.get(k) is not None else None for k in ('point_mm','all_mm','inner_mm')],flush=True)
        facts.append(actual)
    assert len(facts)==len(ids)
    return facts


def pad_gap():
    run,raw,manifest,reg,ev,events=subset('R07S202','2e5d7dd1')
    world=ET.fromstring(raw['actual.xml']).find('worldbody')
    bodies=list(world.iter('body'))
    geoms=bodies[18].findall('geom')
    targets=one(g for g in geoms if int(g.get('contype','1')) or int(g.get('conaffinity','1')))
    for g in geoms:
        assert all(g.get(k)==targets.get(k) for k in ('type','size','pos','quat'))
    assert targets.get('quat')=='1 0 0 0'
    assert targets.get('type')=='box' and targets.get('pos','0 0 0')=='0 0 0'
    size=np.fromstring(targets.get('size'),sep=' ')
    radii=[]
    for tip in (15,17):
        pad=one(bodies[tip-1].findall('geom'))
        assert pad.get('type')=='box'
        radii.append(np.linalg.norm(np.fromstring(pad.get('size'),sep=' ')))
    ops=rows(raw['control/audit.jsonl'])
    data=rows(raw['evaluation/a11.jsonl'])
    result=dict(run=run,box_half=size.tolist(),pad_bound_r_m=radii,archives=manifest,closures=[])
    for op in ops:
        if op['action']!='close':continue
        key=op['receipt']['execution']
        group=[r for r in data if r['key'][0]==key]
        assert len(group)==25*(op['end']-op['start'])+1
        gaps=[]
        for r in group:
            obj=r['objects']['19']
            rz=Rotation.from_quat(np.roll(obj['quat'],-1)).as_matrix()[2]
            top=obj['xyz'][2]+np.abs(rz)@size
            gaps.append(1000*min(p[2]-radius-top for p,radius in zip(r['pads'],radii,strict=True)))
        idx=int(np.argmin(gaps))
        result['closures'].append(dict(execution=key,n=len(group),minimum_guaranteed_separation_mm=gaps[idx],
             minimum_sample=group[idx]['index'],time_s=group[idx]['time'],
             count_actual_rows_with_pads=sum(any(19 in p[2:4] and {15,17}&set(p[2:4]) for p in r['pairs']) for r in group)))
    print('S202 bound',result['closures'],flush=True)
    return result


if __name__=='__main__':
    facts=[item for n in range(101,105) for item in corners('R07S'+str(n))]
    assert len(facts)==19
    save('extrema.json',facts)
    save('pad.json',pad_gap())
