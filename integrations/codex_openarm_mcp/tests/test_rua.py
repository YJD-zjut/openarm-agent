import ast
from pathlib import Path
import pytest
from openarm_agent.action_evidence import supports, REQUIRED, proposals
from openarm_mcp.stage_evidence import free_view_motion
from openarm_mcp.recovery import preparation_context
from openarm_mcp.errors import AdapterError


def test_production_has_no_graph_import():
    for folder in ('src', 'execution_worker', 'planning_worker'):
        for path in Path(folder).rglob('*.py'):
            for node in ast.walk(ast.parse(path.read_text())):
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    names = [getattr(node, 'module', '') or ''] + [a.name for a in node.names]
                    assert all('skill_graph' not in n for n in names), path


@pytest.mark.parametrize('name', REQUIRED)
def test_action_contracts_are_independent(name):
    facts = dict.fromkeys(REQUIRED[name], True)
    facts['closure_state'] = 'open'
    assert name in list(proposals(facts))
    for k in REQUIRED[name]:
        assert not supports(name, {**facts, k: 1})
    assert not supports('unknown', facts)


def test_fresh_view_without_taught_pose():
    record = dict(status='succeeded', action='move_relative', motion_completed=True,
                  contact_candidate_pending=False, release_pending=False,
                  attached_object_ids_before=[], attached_objects_after=[])
    assert free_view_motion(record)
    for key in record:
        assert not free_view_motion({**record, key: None})
    stage = dict(phase='general', stage_token='t', snapshot_incompatible=False,
                 evidence={'free_view_motion': True})
    context = dict(phase='general', stage_token='t', evidence={'local_target_visible': True},
                   visual_assessment={'camera_name':'d435', 'target_visible':True})
    assert preparation_context(stage, context, 's') is None
    for change in ({'snapshot_incompatible':True}, {'stage_token':'changed'}, {'evidence':{}}):
        with pytest.raises(AdapterError):
            preparation_context({**stage, **change}, context, 's')


def test_pose_does_not_need_object_identity():
    from test_observation_workflow import catalog
    _, result = catalog(visible=False)
    assert next(row for row in result['skills'] if row['name']=='move_to_observation_pose')['available']
    assert not result['execution_authorized']


def test_knowledge_matches_deployment():
    import xml.etree.ElementTree as ET
    from openarm_mcp.tools.skills import get_adapter_capabilities
    robot = get_adapter_capabilities()['robot']
    tree = ET.parse(Path(__file__).resolve().parents[3] / robot['model'])
    for i, pair in enumerate(robot['right_joint_1_to_7_rad_model_only'], 1):
        limit = tree.find(f"joint[@name='openarm_right_joint{i}']/limit")
        assert pair == [float(limit.get(k)) for k in ('lower','upper')]


def test_protected_camera_is_not_a_payload():
    import importlib.util
    import json
    root = Path(__file__).resolve().parents[3]
    worker = root/'integrations/codex_openarm_mcp/execution_worker/basic_actions.py'
    spec = importlib.util.spec_from_file_location('basic_worker_fixture',worker)
    basic = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(basic)
    bracket = json.loads((root/'config/scene/measured_20261130.json').read_text())['protected']['right_d435_bracket_envelope']['value']
    attached = [bracket]
    scene = dict(robot_state=dict(attached_collision_objects=attached))
    assert basic.attached_right(scene)==[]
    payload = dict(link_name='openarm_right_hand',object={'id':'unreviewed_item'})
    attached.append(payload)
    assert basic.attached_right(scene)==[payload]
    assert attached[0]==bracket
