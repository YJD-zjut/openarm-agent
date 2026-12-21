"""Independent evaluation masks and contact solve are NEVER passed to the tool."""
from collections import Counter,defaultdict
import hashlib,json,gzip,os,sys
from pathlib import Path
from types import SimpleNamespace
import numpy as np
import cv2
from PIL import Image
from rua_r04a.region_history import measure
from rua_r04.stream import components

out=Path(os.environ['R04_OUTPUT'])
root=Path(sys.argv[1])
for tag in 'ABCD':
    p=root/(out.parent/('R04M-RA09'+tag)/'log').read_text().split()[1]
    rows=json.loads((p/'watch.json').read_bytes())['events']
    ref=rows[0]['reference']
    proxy=SimpleNamespace(run=p,stream_dir=p/'stream',subscriptions={ref:SimpleNamespace(log=rows)})
    output={}; counts=Counter();errors=defaultdict(list)
    for cam in ['d415','d435']:
        result=measure(proxy,ref,cam,[0,0,1,1])
        for v in result['samples']:
            r=v['cue_and_hand']
            assert r['cue_owner'] is r['support'] is r['load'] is None
            output[v['revision']]=r
            counts[cam+'_'+v['identity']]+=1
            if 'bilateral_transition' in r: counts[cam+'_'+r['bilateral_transition']]+=1
            for k,val in r.get('conditional_visible_error_m',{}).items():errors[cam+'_'+k].append(val)
    sid,camera,(x,y)=rows[0]['seed']
    hsv=cv2.cvtColor(np.asarray(Image.open(p/(sid+camera+'.png')).convert('RGB')),cv2.COLOR_RGB2HSV)[y,x].tolist()
    solves=[r for r in map(json.loads,gzip.open(p/'solve.jsonl.gz')) if r['target']=='block0']
    for e,l in zip(rows,map(json.loads,(p/'evaluation/links.jsonl').read_bytes().splitlines()),strict=True):
        assert e['file']==l['file'] and e['evidence']==l['evidence'] and e['state_id']==l['state']
        mask=p/'evaluation'/l['file']
        assert hashlib.sha256(mask.read_bytes()).hexdigest()==l['sha256']
        result=output[e['revision']]
        rec=min(solves,key=lambda r:abs(r['solve_s']-e['time_s']))
        ev=dict(dt_s=rec['solve_s']-e['time_s'],roles=sorted(set(c['role'] for c in rec['contacts'])))
        result['evaluation_only']=ev
        with np.load(p/'stream'/e['file']) as packet,np.load(mask) as truth:
            label,ids,_=components(packet['rgb'],hsv)
            assert len(ids)==result['cue_parts']
            ev['target_pixels']=int(truth['block0'].sum())
            if not ids and ev['target_pixels']:counts['absent_cue_visible_target']+=1
            if len(ids)==1:
                pixels=label==ids[0]
                ev['target']=int((pixels&truth['block0']).sum())
                ev['neighbor']=int((pixels&truth['block1']).sum())
                if not ev['target']:counts['sole_non_target']+=1
                if ev['neighbor']>ev['target']:counts['neighbor_dominates']+=1
    summary=dict(run=p.name,counts=counts,median_mm={k:[len(v),float(np.median(v)*1000)] for k,v in errors.items()})
    print(tag,summary)
    (out/(tag+'.json')).write_text(json.dumps(dict(summary=summary,items=output),indent=2))
    for k in ['time_s','prior','captured_ns','state_id','quat_xyzw']:
        old=rows[2][k];rows[2][k]=None if k!='captured_ns' else 0
        try:measure(proxy,ref,'d415',[0,0,1,1])
        except ValueError:pass
        else:raise AssertionError(k)
        finally:rows[2][k]=old
