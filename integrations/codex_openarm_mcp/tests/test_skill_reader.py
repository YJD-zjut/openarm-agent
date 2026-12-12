import asyncio
from copy import deepcopy
import json
import subprocess
import sys

import pytest
from mcp import types
from openarm_mcp.skill_reader import SkillReader
from openarm_mcp.replay_reader import ReplayReader, CASES
from openarm_mcp.snapshot_store import SnapshotStore
from openarm_mcp.errors import AdapterError
from openarm_mcp.server import create_server


def fixture(source='robot_bridge', phase=None, evidence=None, clock=None):
    store = SnapshotStore(**({'clock': clock} if clock else {}))
    frame = {'source': source, 'valid': True, 'revision': 'test:1', 'depth_bytes': b'test_fixture', 'components': {'intrinsics': {'test': True}, 'joint_state': {'test': True}}}
    if phase:
        frame['task_context'] = {'phase': phase, 'evidence': evidence or {}}
    sid = store.put({'d435': frame})
    from types import SimpleNamespace
    stage=SimpleNamespace(current=lambda *a:{'phase':'global','evidence':{},'stage_token':None,'stage_origin':'isolated_test_fixture'})
    reader = SkillReader(store,stage_evidence=stage)
    body = reader.call('get_available_skills', {'snapshot_id': sid})
    args = dict(snapshot_id=sid, revisions=body['revisions'], source=source,
                state_version=body['state_version'], skill='observe_local', parameters={})
    return reader, args, body


def test_action_evidence_is_used_and_phase_cannot_be_asserted_by_caller():
    reader, args, body = fixture()
    assert reader.choices.__module__ == 'openarm_agent.action_evidence'
    assert body['phase'] == 'global'
    assert reader.call('validate_skill_proposal', args)['accepted']
    with pytest.raises(AdapterError):
        reader.call('get_available_skills', {'snapshot_id': args['snapshot_id'], 'phase': 'aligned'})


@pytest.mark.parametrize('change,reason', [
    ({'skill': 'fly'}, 'unregistered_skill'),
    ({'skill': 'grasp'}, 'proposal_evidence_missing'),
    ({'parameters': {'command': 'do something'}}, 'invalid_or_unavailable_parameter_contract'),
    ({'revisions': {'d435': 'old'}}, 'observation_revision_mismatch'),
    ({'state_version': 'wrong-task'}, 'task_state_version_mismatch'),
    ({'source': 'replay'}, 'observation_source_mismatch'),
])
def test_invalid_proposals(change, reason):
    reader, args, _ = fixture()
    result = reader.call('validate_skill_proposal', {**args, **change})
    assert not result['accepted'] and reason in result['rejection_reasons']
    assert not result['execution_authorized'] and not result['executed']


def test_replay_cannot_be_promoted_to_live():
    reader, args, _ = fixture('replay', 'closed', {'grasp_candidate': True})
    assert not reader.call('validate_skill_proposal', {**args, 'source': 'robot_bridge'})['accepted']


def test_aged_observation_remains_valid_for_analysis_only():
    now = [0.]
    reader, args, _ = fixture(clock=lambda: now[0])
    now[0] = 31.
    result = reader.call('validate_skill_proposal', args)
    assert result['accepted'] and 'snapshot_expired' not in result['rejection_reasons']
    assert result['requires_execution_revalidation'] and not result['execution_authorized']
    assert result['cache_age_seconds']==31.
    assert any(s['available'] for s in reader.call('get_available_skills', {'snapshot_id': args['snapshot_id']})['skills'])


def test_missing_parameter_does_not_invent_geometry():
    reader, args, _ = fixture('replay', 'local', {'local_target_visible': True})
    args.update(skill='prepare_grasp', parameters={})
    assert not reader.call('validate_skill_proposal', args)['accepted']
    args['parameters'] = dict(camera_id='d435', bbox_1000=[100,200,400,500], semantic_target_id='red_cube', grasp_strategy='oblique')
    assert reader.call('validate_skill_proposal', args)['accepted']
    args['parameters']['bbox_1000'] = [400,200,100,500]
    assert not reader.call('validate_skill_proposal', args)['accepted']


def test_original_grasp_admission_is_not_bypassed():
    reader, args, _ = fixture('replay', 'aligned', {'actual_state_fresh': True, 'physical_jaw_placement_supported': True})
    args.update(skill='grasp')
    result = reader.call('validate_skill_proposal', args)
    assert 'closure_state_unconfirmed' in result['rejection_reasons']


@pytest.mark.parametrize('case', list(CASES))
def test_sealed_replay_is_real_file_data_not_mock(case):
    store = SnapshotStore()
    body, images = ReplayReader(store).call({'case_id': case})
    assert body['source'] == 'replay' and body['valid']
    assert images and all(i.type == 'image' for i in images)
    frames=store.get(body['snapshot_id'])['frames']
    if case == 'strategy_observation':
        assert any(f['depth_bytes'] is None and f['errors'].get('depth') for f in frames.values())
    else:
        assert all(f['depth_bytes'] for f in frames.values())
    catalog = SkillReader(store).call('get_available_skills', {'snapshot_id': body['snapshot_id']})
    if case == 'lift_verified':
        assert [s['name'] for s in catalog['skills'] if s['available']] == ['observe_global','observe_local','stop']
    if case == 'grasp_uncertain':
        assert not next(s for s in catalog['skills'] if s['name'] == 'lift')['available']
    assert 'next_skill' not in json.dumps(body)


def test_isolated_guard_still_denies_actions_after_graph_preload():
    code = '''
import sys
from openarm_mcp.skill_reader import preload_contracts
from openarm_mcp.contracts import install_readonly_boundary
from openarm_mcp.errors import BoundaryViolation
choices, admission, registered = preload_contracts()
install_readonly_boundary()
assert list(choices({}))
for module in ('task_runtime.executor', 'rclpy', 'openarm_agent.agent'):
    try: __import__(module)
    except BoundaryViolation: pass
    else: raise AssertionError(module)
assert not any(x in sys.modules for x in ('task_runtime.executor', 'openarm_agent.agent','rclpy'))
'''
    result = subprocess.run([sys.executable, '-I', '-c', code], capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stderr


def test_unequal_camera_contexts_and_missing_geometry_are_rejected():
    reader, args, _ = fixture('replay', 'local', {'local_target_visible': True})
    frame = reader.store.get(args['snapshot_id'])['frames']['d435']
    frame['depth_bytes'] = None
    frame['components'] = {}
    sid = reader.store.put({'d435': frame})
    catalog = reader.call('get_available_skills', {'snapshot_id': sid})
    args.update(snapshot_id=sid, state_version=catalog['state_version'],
                skill='prepare_grasp', parameters=dict(camera_id='d435', bbox_1000=[1,2,3,4], semantic_target_id='cube', grasp_strategy='auto'))
    rejected = reader.call('validate_skill_proposal', args)
    assert {'rgbd_geometry_inputs_missing','robot_state_missing'} <= set(rejected['rejection_reasons'])
    other = deepcopy(frame);other['task_context']['phase'] = 'verified'
    sid = reader.store.put({'d435': frame, 'd415': other})
    with pytest.raises(AdapterError) as e:
        reader.call('get_available_skills', {'snapshot_id': sid})
    assert e.value.code == 'task_observation_mismatch'


def test_real_stdio_graph_and_replay_without_bridge_requests(tmp_path):
    import anyio
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    async def exercise():
        params = StdioServerParameters(command=sys.executable,
            args=['-I','-B','-m','openarm_mcp.server','--bridge','--skills','--replay'])
        with (tmp_path/'stderr').open('w+') as err:
            with anyio.fail_after(20):
                async with stdio_client(params, errlog=err) as streams:
                    async with ClientSession(*streams) as session:
                        await session.initialize()
                        catalog = await session.list_tools()
                        assert len(catalog.tools) == 10
                        replay = await session.call_tool('get_replay_observation', {'case_id':'lift_verified'})
                        assert not replay.is_error
                        sid = replay.structured_content['snapshot_id']
                        skills = await session.call_tool('get_available_skills', {'snapshot_id':sid})
                        b = skills.structured_content
                        result = await session.call_tool('validate_skill_proposal',dict(snapshot_id=sid,
                            state_version=b['state_version'], source='replay', revisions=b['revisions'], skill='stop', parameters={}))
                        assert result.structured_content['accepted'] and not result.structured_content['executed']
                        assert (await session.call_tool('close_gripper', {})).is_error
                        await session.send_ping()
    asyncio.run(exercise())


@pytest.mark.parametrize('case', [[], {}, 0, '../secret', 'not_a_case'])
def test_replay_rejects_arbitrary_paths_and_wrong_types(case):
    with pytest.raises(AdapterError) as e:
        ReplayReader(SnapshotStore()).call({'case_id': case})
    assert e.value.code == 'invalid_replay_case'


def test_image_tools_explain_harness_forwarding_and_capabilities_match_catalog():
    from openarm_mcp.observation_tools import ObservationTools
    store = SnapshotStore()
    obs = ObservationTools(store=store)
    async def exercise():
        server = create_server(obs, SkillReader(store), ReplayReader(store))
        catalog = await server.get_request_handler('tools/list').handler(None, None)
        assert len(catalog.tools) == 10
        for tool in catalog.tools:
            if tool.name in ('get_robot_snapshot','get_camera_image','get_replay_observation'):
                assert 'image(block)' in tool.description
        result = await server.get_request_handler('tools/call').handler(None,
            types.CallToolRequestParams(name='get_adapter_capabilities', arguments={}))
        body = result.structured_content
        assert body['stage'] == '3.4'
        assert set(body['tools']) == {t.name for t in catalog.tools}
        assert body['execution_authorized'] is False
    asyncio.run(exercise())


@pytest.mark.parametrize('args', [['--skills'], ['--replay'], ['--bridge','--replay']])
def test_optin_dependencies_fail_closed(args):
    result = subprocess.run([sys.executable,'-I','-m','openarm_mcp.server',*args],
                            input='',capture_output=True,text=True,timeout=15)
    assert result.returncode == 2 and not result.stdout
    assert 'Traceback' not in result.stderr


def test_atomic_query_and_original_validation_have_same_semantics_and_do_not_refresh_age():
    now=[0.];reader,args,_=fixture(clock=lambda:now[0]);now[0]=95.
    combined=reader.call('get_available_skills',{'snapshot_id':args['snapshot_id'],
        'proposal':{'skill':'observe_local','parameters':{}}})
    atomic=combined['proposal_validation'];separate=reader.call('validate_skill_proposal',args)
    assert atomic['accepted']==separate['accepted'] is True
    assert atomic['rejection_reasons']==separate['rejection_reasons']
    assert reader.store.get(args['snapshot_id'])['cache_age_seconds']==95.
    assert atomic['requires_execution_revalidation'] and not atomic['execution_authorized']


def test_atomic_validation_still_rejects_unknown_skills_and_parameter_injection():
    reader,args,_=fixture()
    for proposal,reason in [({'skill':'fly','parameters':{}},'unregistered_skill'),
                            ({'skill':'observe_local','parameters':{'command':'anything'}},'invalid_or_unavailable_parameter_contract')]:
        result=reader.call('get_available_skills',{'snapshot_id':args['snapshot_id'],'proposal':proposal})['proposal_validation']
        assert not result['accepted'] and reason in result['rejection_reasons']
    with pytest.raises(AdapterError):
        reader.call('get_available_skills',{'snapshot_id':args['snapshot_id'],'proposal':{'skill':'stop','parameters':{},'phase':'local'}})
