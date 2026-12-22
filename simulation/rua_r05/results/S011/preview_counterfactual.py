"""Same original unexecuted preview query, actual pre-contact RGB-D; no rollout.
Reuses original legal-depth predictor, not privileged object collision queries.
"""
import json,sys,hashlib,subprocess
from pathlib import Path
import numpy as np
from r03_plan import predict
root=Path(sys.argv[1]);raw=(root/'20.npz').read_bytes()
ledger,=root.glob('?'*32+'.jsonl')
events=[json.loads(x)for x in ledger.read_bytes().splitlines()]
last=next(e for e in reversed(events)if e['kind']=='authorized')
sample,=[e for e in events if e['kind']=='sample'and e['state']['id']==last['before']['id']]
assert sample['source_index']==20
ops=[json.loads(x)for x in(root/'control/audit.jsonl').read_bytes().splitlines()]
cmd=ops[-1]['cmd']
call,=json.loads((root/'45.response').read_bytes())['choices'][0]['message']['tool_calls']
a=json.loads(call['function']['arguments'])
assert call['function']['name']=='move' and a['frame']=='world' and a['xyz_m']==cmd['xyz'] and a['yaw_world_rad']==0
assert cmd['quat']==[1.,0.,0.,6.123233995736766e-17]
wire=json.loads((root/'45.wire').read_bytes())
assert any(t['function']['name']=='preview_move'for t in wire['tools'])
previews=[e for e in events if e['kind']=='workspace_plan'and e['record']['state']==last['before']['id']and e['record']['prediction']['target']['xyz']==cmd['xyz']and e['record']['prediction']['target']['quat']==cmd['quat']]
assert not previews, 'Do not claim the preview was unselected if an actual matching plan exists'
source=Path('r03_plan.py').read_bytes()
assert source==subprocess.check_output(['git','show','25d4b91a:simulation/r03_plan.py'])
with np.load(root/'20.npz',allow_pickle=False)as pack:p=dict(pack)
assert float(p['time'])==sample['state']['time']==last['before']['time']
assert int(p['steps'])==178
assert np.array_equal(p['eef'],last['before']['eef'])
report=predict(root/'actual.xml',p,p['arm_q'],cmd)
result=dict(original_run=root.name,source='25d4b91a r03_plan.predict, unchanged',
 original_action=call,original_command=cmd,sample=sample,
 hypothetical_preview=report,actual_model_preview_called_for_this_move=False,offered_in_original_wire=True,
 contributor_and_executor='Scientist',independent_review='pending Monitor',
 physical_integrations=0,model_generations=0,
 hashes={str(path.relative_to(root)):hashlib.sha256(path.read_bytes()).hexdigest()for path in(root/'20.npz',root/'45.response',ledger,root/'actual.xml')},
 predictor_sha256=hashlib.sha256(source).hexdigest(),
 scope='Offline capability-availability query at exactly the original goal and prior observed state. Robot geometry/self contact plus legal depth only; no object-truth planner collision queries. Hypothetical warning does not prove Agent received, understood or would use it, nor collision-free paths, full visibility, task failure cause or a successful alternate action. No actual preview was injected or old action replayed.')
print(json.dumps(result,indent=2))
