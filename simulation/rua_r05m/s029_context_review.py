"""Actual input around repeat grasp, without claiming a cognitive cause."""
import hashlib
import json
import os
from pathlib import Path
import sys


def main(root):
    p=Path(root)/'raw/82a0586f941b40f5b920596fb03d7b9a'
    before=json.loads((p/'41.response').read_bytes())['choices'][0]['message']
    raw=(p/'43.wire').read_bytes()
    wire=json.loads(raw)
    goals=[m['content'] for m in wire['messages'] if m['role']=='user'
           and isinstance(m.get('content'),str) and m['content'].startswith('Active goal (')]
    assert len(goals)==1
    active=json.loads(goals[0].split(': ',1)[1].split('\nInitial goal (history):',1)[0])
    original=json.loads((p/'23.wire').read_bytes())
    old_goal=next(m['content']for m in original['messages']if m['role']=='user'
                 and isinstance(m.get('content'),str)and m['content'].startswith('Active goal ('))
    assert json.loads(old_goal.split(': ',1)[1].split('\nInitial goal (history):',1)[0])==active
    historic=next(m['content']for m in wire['messages']if isinstance(m.get('content'),str)
                  and m['content'].startswith('Historical references'))
    records=json.loads(historic[historic.index('[{'):])
    last=next(r for r in records if r.get('execution')=='00d95bdb6f024658ad7ed95a186dbb1f/752')
    assert last['status']=='motion_completed'
    assert last['historical_boundary_only']['step']==307
    assert last['historical_boundary_only']['contact_checks']['empty'] is True
    release=next(r for r in records if r.get('execution')=='00d95bdb6f024658ad7ed95a186dbb1f/715')
    assert release['historical_boundary_only']['command']=='open'
    direct_texts=[m['content']for m in wire['messages']if isinstance(m.get('content'),str)]
    prior_verbatim=any(before['content'] in s for s in direct_texts)
    assert not prior_verbatim
    nextmsg=json.loads((p/'43.response').read_bytes())['choices'][0]['message']
    assert nextmsg['tool_calls']
    out=dict(contributor='Monitor',fixed='67e2a1aa',turn=43,
             wire_sha256=hashlib.sha256(raw).hexdigest(),
             same_active_goal_as_turn23=active,
             original41_assistant_text=before['content'],
             original41_text_preserved_verbatim_in43=False,
             original41_text_accessible_by_recall='Not independently invoked; original archive exists but retrieval benefit untested.',
             historical_release_boundary=release,historical_retreat_boundary=last,
             history_index_count=len(records),actual_next_model_message=nextmsg,
             model_calls=0,physics_steps=0,
             scope='Actual wire content comparison. Direct prior self-assessment was compacted, '
             'while goal identity and actual release/withdrawal boundaries remained in historical index. '
             'Cannot claim all progress evidence was lost, or uniquely blame model/context compression. '
             'No model counterfactual, instruction injection, evaluator truth delivery or fixed stopping rule.')
    Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,indent=2))
    print('same goal and actual release/withdrawal boundaries retained; prior self-assessment not verbatim')


if __name__=='__main__':main(sys.argv[1])
