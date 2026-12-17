"""Archived sample to frozen goal proposal. No simulation or model execution."""
import json
from pathlib import Path
import numpy as np
from r01_b4_archive import audit
from r01_b4_proposal import prepare, recheck
from r01_api import resolve

p=Path('runs/5d23b1bb43304f099659721741968c2f')
e=next(json.loads(x) for x in (p/'69aeca7ecf7c49219fa915a7ef094ffd.jsonl').read_text().splitlines() if json.loads(x).get('kind')=='sample')
with np.load(p/'1.npz',allow_pickle=False) as packet:
    scene=audit(e,packet)
state=e['state']
cmd=next(json.loads(x)['cmd'] for x in (p/'control/audit.jsonl').read_text().splitlines() if json.loads(x).get('cmd') and 'xyz' in json.loads(x)['cmd'])
raw=dict(frame='world',xyz_m=cmd['xyz'],yaw_world_rad=0.)
target=resolve(raw,state)
assert np.allclose(target['quat'],cmd['quat']) and target['xyz']==cmd['xyz']
intent=dict(kind='tcp_goal',frame='world_m',xyz=target['xyz'],quat=target['quat'],source_action=raw)
proposal=prepare(intent,state,[target['xyz']],scene)
assert recheck(proposal,state,scene)=='proposal_valid_only'
assert proposal['intent']['source_action']==raw and proposal['coverage']=='unknown' and not proposal['execution_authorized']
print(json.dumps(dict(snapshot=scene['id'],state=state['id'],target=target['xyz'],proposal=proposal['digest'],oracle_used=False,collision_verified=False,execution=False)))
