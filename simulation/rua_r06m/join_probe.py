"""Development-only synthetic request transport on a real isolated simulation.

Does not infer, command motion, activate a server, or evaluate intelligence.
All synthetic replies carry a fixture tag, no delivery or actual usage claims.
"""
from base64 import b64decode
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import sys

import numpy as np
from PIL import Image
from backend import put
from study import run
from .continuation import Pair
from .goal_windows import trace


class FixtureBody(Pair):
    def begin(self,sim,hist,events):
        hist=super().begin(sim,hist,events)
        path=sim.run/'registration.json'
        meta=json.loads(path.read_bytes())
        meta.update(model='none, synthetic protocol fixture', budget='no model tokens',
                    scoring='no task score, protocol only')
        put(path,meta)
        return hist


class Fixture:
    def __init__(self, profile, first, later):
        self.profile, self.goals = profile, (first, later)
        self.turn = 0
        self.ids = []
        self.tool_hashes = []

    def __call__(self, data):
        # No one of these choices is in the production user-goal adapter.
        turn = self.turn
        self.turn += 1
        history = data['messages']
        self.tool_hashes.append(sha256(json.dumps(data['tools'],sort_keys=True).encode()).hexdigest())
        assert not any(k in data for k in ('max_tokens','execution','grade','score'))
        assert tuple(m['content'] for m in history if m['role']=='user'
                     and isinstance(m['content'],str))==self.goals[:1+(turn>=2)]
        if turn==1 or turn==3:
            self.ids.append(json.loads(history[-2]['content'])['snapshot_id'])
        name=None
        if turn in (0,2):
            name,args = 'get_robot_snapshot',{}
        if turn==3:
            name,args = 'review_snapshot',dict(snapshot_id=self.ids[0],camera='d435')
        msg=dict(role='assistant',content='fixture end, uncertain')
        if name:
            msg=dict(role='assistant',content='',tool_calls=[dict(type='function',id='probe-'+str(turn),
                function=dict(name=name,arguments=json.dumps(args)))])
        return dict(profile=self.profile, synthetic='offline protocol only',
                    capacity=4096,usage=dict(prompt_tokens=5,completion_tokens=2,total_tokens=7),
                    choices=[dict(finish_reason='tool_calls' if name else 'stop',message=msg)])


def main():
    d=Path(os.environ['R04_OUTPUT'])
    first,later='fixture first user request','fixture followup request'
    policy=FixtureBody(task=first,semantic_port=19152)
    fixture=Fixture(policy.profile,first,later)
    root=run(d.name,model=fixture,experiment=policy,limit=None,followup_tasks=(later,))
    event=json.loads((root/'events.json').read_bytes())
    print('termination',event['termination'],event.get('exception'),fixture.turn,flush=True)
    assert event['termination']=='stop' and fixture.turn==5 and len(set(fixture.tool_hashes))==1
    assert not json.loads((root/'operations.json').read_bytes())
    exposures=fixture.ids
    assert len(set(exposures))==2
    provenance=trace(root)
    assert [m['goal'] for m in provenance['turns']]==[0,0,1,1,1]
    assert len(event['calls'])==3
    old,new,review=[x['result'] for x in event['calls']]
    assert old['clock']['sample_s']==new['clock']['sample_s']==event['sim_s']
    assert review['snapshot_id']==exposures[0] and review['historical']
    assert not (review['action_snapshot'] or review['new_observation'] or review['executed'])
    msg=json.loads((root/'4.request.json').read_bytes())['messages'][-1]
    pic=b64decode(msg['content'][-1]['image_url']['url'].split(',',1)[1],validate=True)
    assert sha256(pic).hexdigest()==review['sha256']
    with Image.open(BytesIO(pic)) as reread, Image.open(root/(exposures[0]+'d435.png')) as original:
        np.testing.assert_array_equal(np.asarray(reread),np.asarray(original))
    repo=Path.cwd().parent
    files={}
    for mod in list(sys.modules.values()):
        name=getattr(mod,'__file__',None)
        if not name:
            continue
        p=Path(name).resolve()
        if p.is_relative_to(repo) and p.is_file():
            files[str(p.relative_to(repo))]=sha256(p.read_bytes()).hexdigest()
    info=dict(role='developer synthetic protocol, isolated OpenArm in MuJoCo',real_requests=0,
              real_tokens=0,operations=0,sim_s=event['sim_s'],exposures=exposures,
              review=review,provenance=provenance,tools=fixture.tool_hashes[0],
              registration=json.loads((root/'registration.json').read_bytes()),
              code=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
              imports=files,evidence={p.name:sha256(p.read_bytes()).hexdigest()
                                      for p in root.iterdir() if p.is_file()})
    (d/'probe.json').write_text(json.dumps(info,indent=2,allow_nan=False))
    print(root.name,exposures,review['sha256'],len(files))


if __name__=='__main__':
    main()
