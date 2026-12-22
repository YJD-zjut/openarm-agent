"""Original A09 record audit and isolated feedback/gate controls; zero rollout."""
import argparse
import ast
from copy import deepcopy
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
import mujoco as mj
from rua_r05m.contact_feedback import ContactFeedback, reference_state
from rua_r05m.guard_feedback import GuardFeedback


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('run', type=Path)
    parser.add_argument('body_source', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    checks = []
    hashes = {}

    def load(name):
        data = (args.run / name).read_bytes()
        hashes[name] = hashlib.sha256(data).hexdigest()
        return json.loads(data)

    rows = []
    for turn in (22, 41):
        response = load(f'{turn}.response.json')
        calls = response['choices'][0]['message']['tool_calls']
        call = next(c for c in calls if c['function']['name'] == 'execute_robot_action')
        intent = json.loads(call['function']['arguments'])
        assert intent['gripper_command'] == 'close'
        wire = load(f'{turn+1}.request.json')
        receipt = json.loads(next(m['content'] for m in wire['messages']
                                 if m.get('role') == 'tool' and m.get('tool_call_id') == call['id']))
        assert receipt['dispatched'] is False and receipt['error'] == 'association_uncertain'
        sample = load(intent['contact_ref'] + '.selection.json')
        assert sample['source']['snapshot_id'] == intent['snapshot_id']
        assert sample['assumed_center_base_m'] is None and sample['center_source'] == 'unknown'
        rows.append(dict(turn=turn, intent=intent, receipt=receipt, selection=sample))
    checks.append('Both original close requests refused before dispatch, caller-center absent')

    # Execute exactly the original prerequisite functions from the fixed source,
    # with synthetic privileged ownership solely to isolate center necessity.
    raw = args.body_source.read_bytes()
    tree = ast.parse(raw)
    klass = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'Bound')
    nodes = [next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'candidates')]
    nodes += [deepcopy(next(n for n in klass.body if isinstance(n, ast.FunctionDef) and n.name == name))
              for name in ('owner', 'verified')]
    scope = dict(np=np, mj=mj, contact_name=lambda m, g: 'fixture')
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(args.body_source), 'exec'), scope)
    sample = deepcopy(rows[0]['selection'])
    sample['pixel'] = [0, 0]
    fake = SimpleNamespace(m=None, visible_ids={'d435': np.array([[[1, int(mj.mjtObj.mjOBJ_GEOM)]]])},
                           layout={'fixture': 0}, d=SimpleNamespace(qpos=np.zeros(3)))
    assert scope['owner'](fake, sample) is None
    sample['assumed_center_base_m'] = [0, 0, 0]
    assert scope['owner'](fake, sample) == 'fixture'
    sample['assumed_center_base_m'] = [1, 0, 0]
    assert scope['owner'](fake, sample) is None
    checks.append('Actual frozen owner function: absent rejects, matching synthetic center passes, wrong rejects')

    sample = deepcopy(rows[0]['selection'])
    sid = sample['source']['snapshot_id']
    def current(value):
        if value != sid:
            raise ValueError('stale_snapshot')
    sim = SimpleNamespace(targets={'ref': ({'snapshot_id': sid}, sample)}, current=current)
    original = deepcopy(sim.targets)
    for key, expected in [('ref', True), ('missing', False), (None, False), ([], False)]:
        state = reference_state(sim, key)
        assert state['reference_present'] is expected
        assert state['dispatch_authorization'] is None and state['association_verified'] is None
    assert reference_state(sim, 'ref')['center_hypothesis_present'] is False
    assert reference_state(sim, 'ref')['snapshot_fresh'] is True
    assert original == sim.targets
    sim.targets['stale'] = ({'snapshot_id': 'old'}, sample)
    assert reference_state(sim, 'stale')['snapshot_fresh'] is False
    sim.targets['center'] = ({'snapshot_id': sid}, dict(sample, assumed_center_base_m=[0, 0, 0]))
    assert reference_state(sim, 'center')['center_hypothesis_present'] is True
    assert reference_state(sim, 'center')['association_verified'] is None
    checks.append('Missing/invalid/stale/present references; public records immutable; present center does not verify')

    policy = ContactFeedback('ordinary')
    refusal = dict(error='association_uncertain', dispatched=False)
    intent = dict(gripper_command='close', contact_ref='ref')
    with patch.object(GuardFeedback, 'call', return_value=refusal):
        result = policy.call(sim, 'execute_robot_action', intent, None)
        assert result['error'] == refusal['error'] and result['dispatched'] is False
        assert result['contact_reference_state']['center_hypothesis_present'] is False
        assert refusal == dict(error='association_uncertain', dispatched=False)
        assert policy.call(sim, 'check_motion', intent, None) is refusal
        assert policy.call(sim, 'execute_robot_action', dict(gripper_command='open'), None) is refusal
    for other in (dict(error='controller_unknown'), dict(error='association_uncertain', dispatched=True),
                  dict(status='completed'), dict(error='ik_unreachable', dispatched=False)):
        with patch.object(GuardFeedback, 'call', return_value=other):
            assert policy.call(sim, 'execute_robot_action', intent, None) is other
    with patch.object(GuardFeedback, 'call', side_effect=RuntimeError('unknown execution')):
        try:
            policy.call(sim, 'execute_robot_action', intent, None)
        except RuntimeError as exc:
            assert str(exc) == 'unknown execution'
        else:
            raise AssertionError('Unknown write exception swallowed')
    checks.append('Opt-in attachment only on explicit pre-dispatch close rejection; unknown/other replies unchanged')
    report = dict(run_id=args.run.name, raw_sha256=hashes,
                  original_body_sha256=hashlib.sha256(raw).hexdigest(), checks=checks,
                  original_close_records=rows, candidate_reply=result,
                  model_calls=0, new_sim_instances=0, physical_integrations=0,
                  scope='Original-record audit + synthetic exact-source prerequisite/feedback controls. '
                        'No privileged actual owner reconstruction, safe-grasp proof, independent adoption or policy benefit.')
    args.output.write_text(json.dumps(report, indent=2))
    print(json.dumps(dict(checks=checks, model_calls=0, physical_integrations=0)))


if __name__ == '__main__':
    main()
