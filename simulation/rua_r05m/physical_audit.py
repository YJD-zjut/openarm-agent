"""Independent aggregation of original a11 rows, not geometry regeneration."""
import hashlib
import json
import math
import os
import sys
import tarfile
from pathlib import Path

# Frozen Panda protocol body-to-finger-side mapping, not an OpenArm mapping.
SIDE={14:0,15:0,16:1,17:1}

def distance(a,b):return math.sqrt(sum((x-y)**2 for x,y in zip(a,b)))

def summarize(rows):
    assert all(a['time']<=b['time']+1e-10 for a,b in zip(rows,rows[1:]))
    assert not any(row['error'] for row in rows)
    physical=[row for row in rows if not row['terminal']]
    assert len(physical)%25==0
    assert all(abs(row['time']-index*.002)<1e-8 for index,row in enumerate(physical))
    out={}
    settled=next((row for row in reversed(rows) if row['key'][0]=='init'),None)
    for target in ('19','21'):
        initial=rows[0]['objects'][target];final=rows[-1]['objects'][target]
        def bilateral(row):
            return {SIDE[a] for a,b,ok in row['fingers'] if ok and str(b)==target}=={0,1}
        def carried(row):return bilateral(row) and not row['objects'][target]['links']
        def supported_unheld(row):
            return bool(row['objects'][target]['links']) and not any(str(b)==target for _,b,_ in row['fingers'])
        def tail(predicate):
            start=len(rows)-1
            while start>=0 and predicate(rows[start]):start-=1
            return None if start==len(rows)-1 else rows[-1]['time']-rows[start+1]['time']
        first_air=next((row for row in rows if carried(row) and row['objects'][target]['xyz'][2]-initial['xyz'][2]>.03),None)
        out[target]=dict(initial_xyz_m=initial['xyz'],final_xyz_m=final['xyz'],
            rise_from_recorded_initial_m=final['xyz'][2]-initial['xyz'][2],
            max_rise_from_recorded_initial_m=max(row['objects'][target]['xyz'][2]-initial['xyz'][2] for row in rows),
            recorded_final_clearance_m=final['clearance'],final_support_links=final['links'],
            final_bilateral=bilateral(rows[-1]),continuous_final_bilateral_unsupported_s=tail(carried),
            continuous_final_supported_no_fingers_s=tail(supported_unheld),
            first_bilateral_unsupported_above_30mm_s=None if first_air is None else first_air['time'],
            displacement_after_first_air_m=None if first_air is None else [x-y for x,y in zip(final['xyz'],first_air['objects'][target]['xyz'])],
            max_excursion_from_initial_m=max(distance(row['objects'][target]['xyz'],initial['xyz']) for row in rows))
        if settled is not None:
            baseline=settled['objects'][target]['xyz'][2]
            out[target].update(settled_initial_sim_s=settled['time'],settled_initial_z_m=baseline,
                max_rise_from_settled_initial_m=max(row['objects'][target]['xyz'][2]-baseline for row in rows),
                final_rise_from_settled_initial_m=final['xyz'][2]-baseline)
    return dict(control_steps=len(physical)//25,integration_pre_scan_rows=len(physical),
                total_rows=len(rows),last_recorded_sim_s=rows[-1]['time'],objects=out,
                limitation='Uses original recorded objects/clearance/finger flags; no compiled XML geometry recomputation, no semantic target identity certification, no task success or supervision label.')

def main():
    with tarfile.open(sys.argv[1]) as tar:
        result={}
        for case in ('S001','S002','S003'):
            name=case+'/evaluation/a11.jsonl';data=tar.extractfile(name).read()
            manifest=json.loads(tar.extractfile(case+'/files.json').read())
            assert hashlib.sha256(data).hexdigest()==manifest['evaluation/a11.jsonl']
            result[case]=summarize(list(map(json.loads,data.splitlines())))
    Path(os.environ['R04_OUTPUT'],'physical.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result,indent=2))

if __name__=='__main__':main()
