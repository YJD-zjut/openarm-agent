"""Posthoc existing S011 only; no step/model call or active input modification.
Physical IDs below are fixed R04F evaluator-only bindings, never Agent inputs.
"""
import json,hashlib,sys
from pathlib import Path
import mujoco as mj
from r04b_tasks_score import motion
from rua_r05.payload_window import audit as payload
from rua_r05.completed_run import collect
root=Path(sys.argv[1]);ledger,=root.glob('?'*32+'.jsonl')
events=[json.loads(x)for x in ledger.read_bytes().splitlines()]
assert events[-1]['kind']=='end'
follow,=[e for e in events if e['kind']=='research_followup']
boundary=next(e['state']for e in events if e['kind']=='sample'and e['state']['id']==follow['state_id'])
physical=root/'evaluation/a11.jsonl'
rows=[json.loads(x)for x in physical.read_bytes().splitlines()]
first=motion([r for r in rows if r['time']<=boundary['time']])
ops=[json.loads(x)for x in(root/'control/audit.jsonl').read_bytes().splitlines()]
last=ops[-1]
assert last['error']=='contact_latch' and not last['errors']
assert last['receipt']['first']==dict(sample=[2,5],reason='forbidden',part='palm',binding=None)
contacts=[(r,[p for p in r['pairs']if set(p[2:4])=={12,23}])for r in rows]
contacts=[(r,p)for r,p in contacts if p]
m=mj.MjModel.from_xml_path(str(root/'actual.xml'))
assert m.geom(66).name=='gripper0_hand_collision'
assert all(66 in p[:2]for r,ps in contacts for p in ps)
summary=collect(root)
result=dict(run=root.name,source='25d4b91a',contributor='Scientist',executor='Scientist',independent_review='pending Monitor',
 root_requests=summary['root_requests'],root_responses=summary['root_responses'],root_usage=summary['root_usage'],
 first_goal=dict(answer_turn=next(e['turn']for e in events if e['kind']=='answer'),
                 boundary=boundary,physical=first),
 second_goal=payload(root),
 final_contact=dict(first_time_s=contacts[0][0]['time'],first_substep=contacts[0][0]['index'],
                    first_pairs=contacts[0][1],affected_samples=len(contacts),
                    deepest_recorded_distance_m=min(p[4]for r,ps in contacts for p in ps),
                    offline_geometry_names={str(i):m.geom(i).name for i in (66,119,126)},
                    scope='Palm body12 contacts background body23, not intended blue body21. Legacy asset names are not supplied target identities.'),
 last_native_operation=last,closure=summary['closure'],end=events[-1],
 batch_exit=dict(code=1,reason='Administrative wrapper raised on locked=True after native process returned; not a new inference/worker crash'),
 intervention=dict(optional_asset_read_present=True,point_sheet=False,sheet_benefit=None),
 hashes={str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest()for p in(ledger,physical,root/'actual.xml',root/'control/audit.jsonl')},
 interpretation='First placement supported by independent physical samples. Second task no lift; known contact interruption with retained isolation. Endpoint residual is not the stop cause. Neither whole-run negative cognitive supervision nor generic motion infeasibility is established. No automatic retry.')
print(json.dumps(result,indent=2))
