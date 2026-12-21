"""Retrospective controls on B01. No inference, model imports or physics."""
from pathlib import Path
from hashlib import sha256
from io import BytesIO
import json, base64, gzip, os, sys

import numpy as np
from PIL import Image

def read(p):
    return json.loads(p.read_bytes())

def image(im):
    return np.array(Image.open(BytesIO(base64.b64decode(im['image_url']['url'].split(',')[1]))))

def evidence(p):
    for n in (1,2):
        req=read(p/f'{n}.request.json')
        pixels=[image(im) for im in req['messages'].pop()['content']]
        yield req,pixels

def main():
    src=Path(sys.argv[1])
    out=Path(os.environ['R04_OUTPUT'])
    reports=[read(src/f'X{i}.json') for i in range(11,20)]
    seed=None
    by_condition={}
    times=[]
    requests=set()
    rows=[]
    for report in reports:
        p=Path('runs')/report['run']
        calls=list(evidence(p))
        pre,post=[c[1] for c in calls]
        if seed is None:seed=calls
        assert [c[0] for c in calls]==[c[0] for c in seed]
        compare=by_condition.setdefault(report['condition'],post)
        for n in (1,2):
            reply=read(p/f'{n}.response.json')
            key=reply['bridge_request_id']
            assert key and key not in requests
            requests.add(key)
        log=list(map(json.loads,(p/'activity.jsonl').read_bytes().splitlines()))
        event={r['kind']:r for r in log}
        ta=event['resolve']['sim_s']
        rows3=[r for r in map(json.loads,gzip.open(p/'solve.jsonl.gz')) if r['target']=='block1' and r['solve_s']>=ta]
        assert rows3 and rows3[0]['solve_s']==ta
        geoms={tuple(sorted(c['geom'])) for r in rows3 for c in r['contacts']
               if c['role']=='hand' and c['force_N'] is not None}
        body={tuple(c['body']) for r in rows3 for c in r['contacts'] if c['role']=='hand'}
        dx=np.array([r['xyz_m'][0]-rows3[0]['xyz_m'][0] for r in rows3])*np.sign(report['delta_m'][0])*1000
        # Descriptive landmarks only, not arrival or safety thresholds.
        landmarks={str(x):next((r['solve_s']-ta for r,d in zip(rows3,dx) if d>=x),None) for x in (.1,1,10,25)}
        row=dict(tag=report['tag'],pre_changed_px=[int(np.any(x!=y,2).sum()) for x,y in zip(pre,seed[0][1])],
                 post_changed_px_in_condition=[int(np.any(x!=y,2).sum()) for x,y in zip(post,compare)],
                 post_rgb_sha256=[sha256(i.tobytes()).hexdigest() for i in post],
                 geometry_pairs=sorted(geoms),body_pairs=sorted(body),directional_mm_since_dispatch_s=landmarks,
                 max_backwards_mm=float(max(0,-dx.min())),min_z_excursion_mm=float(min(r['xyz_m'][2]-rows3[0]['xyz_m'][2] for r in rows3)*1000),
                 first_response_to_pick_s=(event['pick_boundary']['ns']-report['first']['ready'])*1e-9,
                 available_to_dispatch_s=(event['resolve']['ns']-report['updated']['ready'])*1e-9,
                 dispatch_to_receipt_wall_s=(event['receipt']['ns']-event['resolve']['ns'])*1e-9,
                 dispatch_to_receipt_sim_s=event['receipt']['sim_s']-ta,
                 receipt_to_end_sim_s=event['after_follow']['sim_s']-event['receipt']['sim_s'])
        print(row['tag'],row['pre_changed_px'],row['post_changed_px_in_condition'],row['body_pairs'],
              np.round([row['available_to_dispatch_s'],landmarks['1'],row['max_backwards_mm']],4))
        rows.append(row)
    times=np.array([r[k]['service_roundtrip_s'] for r in reports for k in ('first','updated')])
    print('requests',len(requests),'tokens',sum(r[k]['tokens'] for r in reports for k in ('first','updated')),
          'wall p0/50/95/100',np.quantile(times,[0,.5,.95,1]))
    (out/'controls.json').write_text(json.dumps(rows,allow_nan=False,indent=2))
if __name__=='__main__':
    main()
