"""Post-run only. Neither RGB-D nor privileged forces are sent to a running policy."""
from pathlib import Path
import json,gzip,tempfile,os
import numpy as np
from evaluate import evaluate
from model import axes
out=Path(os.environ['R04_OUTPUT'])
read=lambda p:json.loads(p.read_bytes())
for n in ('05','07'):
    for t in 'ABCD':
        name='RB'+n+t
        job=out.parent/('R04M-'+name)
        status=(job/'exit').read_text().split()[-1]
        p=Path('runs')/(job/'log').read_text().split()[1]
        ops=read(p/'operations.json')
        stages=read(p/'stages.json')
        calls=read(p/'developer.json')['calls']
        with tempfile.TemporaryDirectory() as tmp:
            for f in p.glob('*'):
                if f.name!='evaluation.json':(Path(tmp)/f.name).symlink_to(f.resolve())
            score=evaluate(tmp)
        target,other=sorted(score['objects'],key=lambda x:x['block']!=('block1' if n=='05' and t in 'AB' else 'block0'))
        a=[x for x in map(json.loads,gzip.open(p/'solve.jsonl.gz')) if x['target']==target['block']]
        assert all(x['run']==p.name for x in a)
        def contact(x):
            table=[c for c in x['contacts'] if c['role']=='table']
            return [x['solve_s'],min([0]+[c['gap_m'] for c in table]),sum(c['force_N'][2] for c in table),
                    sum(c['force_N'][2] for c in x['contacts'] if c['role']=='hand')]
        r=dict(run=p.name,exit=status,actor='developer',target=target,neighbor=other,
            stages=[x['label'] for x in stages],actions=score['receipts'],last_solve=contact(a[-1]),
            max_joint_tracking_rad=max((x.get('peak_joint_tracking_rad',0.) for x in stages),default=None),
            joint_scope='right arm reference vs measured, max over logged stages; not an external measurement')
        if n=='05':
            r.update(stop=ops[0].get('reason'),option=calls[1]['result']['options'][0],
                contact_tail_time_gap_tableFz_handFz=list(map(contact,a[-20:])))
        if n=='07':
            r['ik']=[x['result']['solution_found'] for x in calls if x['tool']=='plan_center']
            if len(stages)>=2:
                T=np.asarray(stages[1]['actual_tcp'])
                delta=T[:3,3]-np.array(stages[1]['initial_tcp'])[:3,3]
                r.update(angle_deg=np.degrees(np.arccos(-T[:3,2]@axes[:,2])),
                         travel_deg=np.degrees(np.arccos(-delta@axes[:,2]/np.linalg.norm(delta))))
        print(name,status,r['actions'],r.get('ik'),r.get('angle_deg'),r.get('travel_deg'),target['held'],
              round(target['lift_m']*1000,3),target['bilateral_off_table_last_100'],round(other['excursion_m']*1000,3),r['max_joint_tracking_rad'])
        (out/(name+'.json')).write_text(json.dumps(r,indent=2))
