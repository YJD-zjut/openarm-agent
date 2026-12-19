"""Read only. Only print public measurements, never absolute archive paths."""
import hashlib, json, sys, subprocess
from collections import Counter
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from backend import target

if not __debug__:
    raise RuntimeError('assertions required')
repo, old = sys.argv[1:]
old = Path(old)
def check(data, entry):
    assert len(data)==entry['bytes']
    assert hashlib.sha256(data).hexdigest()==entry['sha256']
    return json.loads(data) if data.lstrip().startswith(b'[') else data

files=json.loads((old/'manifest.json').read_bytes())['files']
for name in ['results.jsonl','scene_results.jsonl']:
    path='constraint_experiments/v233_task_constraints_20261210/'+name
    b=check((old/path).read_bytes(),files[path])
    rows=list(map(json.loads,b.splitlines()))
    print(name,files[path]['sha256'],len(rows))
    if name=='results.jsonl':
        print(Counter((r['trial'],r['mode'],r['success']) for r in rows))
    else:
        print(Counter((r['trial'],r['result']['status']) for r in rows))

for folder in ('v241_grasp_002_20261210','v25_e2_basic_actions_004_20261210','v25_e2_basic_actions_005_20261210'):
    def read(key):
        return subprocess.check_output(['git','-C',repo,'show','d6f50a2:grasp/'+folder+'/'+key])
    manifest=json.loads(read('MANIFEST.json'))['files']
    def verified(key):
        b=read(key)
        check(b,manifest[key])
        return json.loads(b)
    summary=verified('SUMMARY.json')
    print(folder,summary.get('production_commit',summary.get('commit')))
    if folder.startswith('v241'):
        print({k:summary[k] for k in ('motion_completed','human_interventions','strict_no_intervention_success','object_grasp_confirmed_executor','independent_quantitative_verification')})
        for k in sorted(manifest):
            if k.startswith('execution/skills/') and k.endswith('/execution/result.json'):
                row=verified(k)
                print(k.split('/')[2],row.get('status'),row.get('motion_completed'),list(row)[:5])
        continue
    for k in sorted(manifest):
        if k.startswith('execution/runtime/skills/general_') and k.endswith('/request.json') and k.count('/')==4:
            a=verified(k)['request']
            result=k.replace('request.json','result.json')
            if result not in manifest:
                print(k.split('/')[3],'missing result')
                continue
            r=verified(result)
            print(k.split('/')[3],a['action'],a.get('frame'),a.get('gripper_command'),r['status'],r.get('failure_type'),r.get('motion_completed'),r.get('gripper_outcome'))
            if a['action']=='move_relative' and r.get('goal_tcp') is not None:
                t=target(np.array(r['relative_reference']['tcp']),a)
                assert np.allclose(t,r['goal_tcp'],rtol=0,atol=1e-10)
                if r.get('actual_tcp') is not None:
                    actual=np.array(r['actual_tcp'])
                    print('goal replay OK',a['translation_m'],a['rotation_vector_rad'],'FK mm, deg',
                          np.linalg.norm(t[:3,3]-actual[:3,3])*1000,
                          np.rad2deg(Rotation.from_matrix(actual[:3,:3]@t[:3,:3].T).magnitude()))
