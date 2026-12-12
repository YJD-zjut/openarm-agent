import pytest
from openarm_mcp.skill_reader import SkillReader
from openarm_mcp.snapshot_store import SnapshotStore
from openarm_mcp.errors import AdapterError


def setup():
    from unittest.mock import Mock
    store = SnapshotStore()
    sid = store.put({'d415': {'source': 'robot_bridge', 'valid': True, 'revision': 'r1', 'components': {}}})
    stage=Mock();stage.current.return_value={'phase':'global','evidence':{},'stage_token':None,'stage_origin':'mock_global'}
    return SkillReader(store,stage_evidence=stage), sid


def assessment(sid, revision='r1'):
    return {'snapshot_id': sid, 'task_goal': '观察红块，只规划', 'target_assessment': {
        'camera_name': 'd415', 'revision': revision, 'target_visible': True, 'reason': '图像中看到红色方块'}}


def test_bound_assessment_uses_existing_global_graph_without_phase_promotion():
    reader, sid = setup()
    r = reader.call('get_available_skills', assessment(sid))
    assert r['phase'] == 'global'
    assert r['task_context']['visual_assessment']['target_visible']
    admitted = {s['name'] for s in r['skills'] if s['evidence_supported']}
    assert 'move_to_observation_pose' in admitted
    assert 'prepare_grasp' not in admitted and 'grasp' not in admitted
    again = reader.call('get_available_skills', {'snapshot_id': sid})
    assert again['state_version'] == r['state_version']
    assert not again['execution_authorized']


def test_revision_mismatch_rejected():
    reader, sid = setup()
    with pytest.raises(AdapterError): reader.call('get_available_skills', assessment(sid, 'old'))


def test_replacing_assessment_requires_new_observation():
    reader, sid = setup()
    reader.call('get_available_skills', assessment(sid))
    args = assessment(sid); args['target_assessment']['target_visible'] = False
    with pytest.raises(AdapterError): reader.call('get_available_skills', args)
