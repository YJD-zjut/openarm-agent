"""Mock continuation orchestration + actual stdio discovery; never real motion."""
import importlib.util,json
from pathlib import Path
from unittest.mock import Mock,patch
from types import SimpleNamespace
import pytest
from openarm_mcp.skill_execution import schema,SkillExecution,ROOT
from openarm_mcp.skill_preparation import SkillPreparation,metadata
from openarm_mcp.errors import AdapterError


def worker():
    import sys
    sys.path.insert(0,str(ROOT/'src'))
    path=ROOT/'integrations/codex_openarm_mcp/execution_worker/continuation.py'
    spec=importlib.util.spec_from_file_location('continuation_test',path)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m


@pytest.mark.parametrize('skill',['visual_align','grasp','lift'])
def test_fixed_dispatch_uses_original_actuator_only(skill):
    w=worker();reader=Mock(return_value={'driver_pid':5});a=Mock();scene=Mock()
    spec={'candidate':{'key_tcp_poses':{'grasp':'g','lift':'l'}},'assessment':{'grasp_ready':True,'concrete_blockers':[]},'decided_unix_ns':1}
    ctx={'request':{}};m={'driver_pid':5}
    w.dispatch(skill,spec,m,reader=reader,actuators=a,context=ctx,carried_scene_check=scene)
    if skill=='grasp':
        a.close.assert_called_once();a.final_approach.assert_not_called()
        assert ctx['request']['decided_unix_ns']==1
    else:
        assert a.final_approach.call_args.args[0]['final_approach']['goal']==('g' if skill=='visual_align' else 'l')
    assert scene.call_count==(1 if skill=='lift' else 0)


@pytest.mark.parametrize('skill',['visual_align','grasp','lift'])
def test_driver_change_never_calls_actuator(skill):
    a=Mock();r=worker().dispatch(skill,{}, {'driver_pid':1},reader=lambda:{'driver_pid':2},actuators=a,context={},carried_scene_check=Mock())
    assert r['status']=='failed' and not a.mock_calls


def test_carried_geometry_failure_never_sends_lift():
    a=Mock();scene=Mock(side_effect=ValueError('missing attached geometry'))
    with pytest.raises(ValueError):worker().dispatch('lift',{}, {'driver_pid':1},reader=lambda:{'driver_pid':1},actuators=a,context={},carried_scene_check=scene)
    assert not a.mock_calls


@pytest.mark.parametrize('world,attached',[([],[]),([{'id':'current_target_red_cube'}],[]),
    ([{'id':'current_target_red_cube'}],[{'object':{'id':'current_target_red_cube'}}]),
    ([],[{'object':{'id':'current_target_red_cube'}}]*2)])
def test_missing_duplicate_or_world_carried_copy_rejected(world,attached):
    with pytest.raises(ValueError):worker().require_carried_scene({'world':{'collision_objects':world},'robot_state':{'attached_collision_objects':attached}})


def test_original_attached_scene_is_not_rewritten_or_touchlinks_relaxed():
    a={'object':{'id':'current_target_red_cube'},'touch_links':[]}
    assert worker().require_carried_scene({'world':{'collision_objects':[]},'robot_state':{'attached_collision_objects':[a]}}) is a


@pytest.mark.parametrize('skill',['visual_align','grasp','lift'])
def test_default_new_skills_remain_disarmed_and_model_has_no_coordinate_channel(skill):
    assert skill in schema()['properties']['skill']['enum']
    with patch('openarm_mcp.skill_execution.subprocess.run',return_value=SimpleNamespace(returncode=0,stdout='{"status":"validated_not_executed"}')) as call:
        SkillExecution().call({'skill':skill,'bundle_id':'program_bundle'})
        assert '--execute' not in call.call_args.args[0]
    with pytest.raises(AdapterError):SkillExecution().call({'skill':skill,'bundle_id':'program_bundle','goal':[1,2,3]})


def test_preparation_replay_rejected_and_binary_arrays_never_sent_as_text():
    store=Mock();store.get.return_value={'frames':{'d415':{'source':'replay'}}}
    with pytest.raises(AdapterError):SkillPreparation(store).call({'skill':'visual_align','parent_bundle_id':'x','snapshot_id':'s','assessment':{'revisions':{},'target_still_applicable':True,'reason':'seen'}})
    assert metadata({'frames':{'x':{'depth_bytes':b'huge','revision':'r'}}})=={'frames':{'x':{'revision':'r'}}}


def test_contact_candidate_cannot_be_promoted_to_scene_attachment(tmp_path):
    b=Mock();b.read.return_value={'world':{'collision_objects':[]},'robot_state':{'attached_collision_objects':[]}}
    with pytest.raises(ValueError,match='visual_grasp_confirmation'):
        worker().confirm_attachment(b,{}, {'grasp_confirmed':False},tmp_path)
    b.apply.assert_not_called()


@pytest.mark.parametrize("use_support",[False,True])
def test_visual_confirmation_uses_original_scene_transaction_and_same_identity(tmp_path,use_support):
    from copy import deepcopy
    import numpy as np
    protected=json.loads((ROOT/'config/scene/measured_20261130.json').read_text())['protected']
    world=[deepcopy(v['value']) for v in protected.values() if v['location']=='world']
    attached=[deepcopy(v['value']) for v in protected.values() if v['location']=='attached']
    obj={'id':'current_target_red_cube','header':{'frame_id':'world'},
         'pose':{'position':{'x':.2,'y':0.,'z':.35},'orientation':{'x':0.,'y':0.,'z':0.,'w':1.}},
         'primitives':[{'type':1,'dimensions':[.05]*3}],
         'primitive_poses':[{'position':{'x':0.,'y':0.,'z':0.},'orientation':{'x':0.,'y':0.,'z':0.,'w':1.}}]}
    world.append(obj)
    class Backend:
        def __init__(self):self.scene={'world':{'collision_objects':world},'robot_state':{'attached_collision_objects':attached}};self.diffs=[]
        def read(self):return deepcopy(self.scene)
        def apply(self,diff):
            self.diffs.append(deepcopy(diff))
            for section,key in [('world','collision_objects'),('robot_state','attached_collision_objects')]:
                for value in diff.get(section,{}).get(key,[]):
                    oid=value.get('id') if section=='world' else value['object']['id']
                    items=self.scene[section][key];items[:]=[x for x in items if (x.get('id') if section=='world' else x['object']['id'])!=oid]
                    operation=value.get('operation',0) if section=='world' else value['object'].get('operation',0)
                    if operation!=1:items.append(deepcopy(value))
            return True
    b=Backend()
    candidate=({'carry_support_geometry':{'surface':{'normal_base':[0.,0.,1.],
        'major_axis_base':[1.,0.,0.],'top_center_base_m':[.2,0.,.375]},
        'revision':'support-frame','source':'same_frame_observed_support'}} if use_support else {})
    for iteration in range(2):
        r=worker().confirm_attachment(b,{'T_base_tcp':np.eye(4).tolist()},
            {'grasp_confirmed':True,'revisions':{'d435':'new-wrist'},'reason':'Mock visual evidence'},tmp_path,candidate=candidate)
        if iteration==0:
            assert r['state']=='ATTACHED' and not r['attachment']['touch_links']
    assert not any(x['id']=='current_target_red_cube' for x in b.read()['world']['collision_objects'])
    assert len([x for x in b.read()['robot_state']['attached_collision_objects'] if x['object']['id']=='current_target_red_cube'])==1
    assert all('allowed_collision_matrix' not in d for d in b.diffs)


def test_real_stdio_discovers_preparation_and_continuations_but_rejects_replay():
    import asyncio
    from mcp import ClientSession,StdioServerParameters
    from mcp.client.stdio import stdio_client
    async def check():
        p=StdioServerParameters(command=str(ROOT/'integrations/codex_openarm_mcp/.venv/bin/python'),args=['-I','-B','-m','openarm_mcp.server','--bridge','--skills','--replay','--grasp-preview','--skill-execution'])
        async with stdio_client(p) as io:
            async with ClientSession(*io) as s:
                await s.initialize();tools=(await s.list_tools()).tools
                assert len(tools)==18
                assert 'get_operation_status' in [t.name for t in tools]
                assert next(t for t in tools if t.name=='prepare_skill_execution').annotations.read_only_hint
                e=next(t for t in tools if t.name=='execute_skill')
                assert set(e.input_schema['properties']['skill']['enum'])=={'move_to_observation_pose','approach','visual_align','grasp','lift','retreat_for_observation'}
                replay=await s.call_tool('get_replay_observation',{'case_id':'target_identified'})
                r=await s.call_tool('prepare_skill_execution',{'skill':'visual_align','parent_bundle_id':'x','snapshot_id':replay.structured_content['snapshot_id'],
                    'assessment':{'revisions':{},'target_still_applicable':True,'reason':'offline replay not live'}})
                assert r.is_error and r.structured_content['error']['code']=='live_snapshot_required'
                await s.send_ping()
    asyncio.run(check())


@pytest.mark.parametrize('skill,phase',[('visual_align','approached'),('grasp','aligned'),('lift','closed')])
def test_program_bundle_binding_disarmed_and_unknown_result_never_retries(tmp_path,monkeypatch,skill,phase):
    import hashlib,sys
    from openarm_mcp.skill_reader import preload_contracts
    preload_contracts();w=worker();monkeypatch.setattr(w,'BASE',tmp_path)
    parent=tmp_path/'parent';parent.mkdir()
    candidate={'face_alignment':{'policy':'opposing_box_faces_v2'},'key_tcp_poses':{'pregrasp':[[1]],'grasp':[[2]],'lift':[[3]]}}
    (parent/'opening_preparation.json').write_text(json.dumps({'candidate':candidate}))
    (parent/'ros_environment.json').write_text('{}')
    manifest={'driver_pid':5,'sha256':{n:hashlib.sha256((parent/(n+'.json')).read_bytes()).hexdigest() for n in ('opening_preparation','ros_environment')}}
    (parent/'bundle.json').write_text(json.dumps(manifest))
    stage={'phase':phase,'stage_token':'current','receipt':{'bundle_id':'parent'},'evidence':{}}
    monkeypatch.setattr('openarm_mcp.stage_evidence.StageEvidence.current',lambda self,*a:stage)
    snapshot={'frames':{'d415':{'source':'robot_bridge','revision':'global:new'},'d435':{'source':'robot_bridge','revision':'local:new'}}}
    facts={'actual_state_fresh':True,'correction_target_reviewed':True,'physical_jaw_placement_supported':True,
           'closure_state':'open','readiness':{'revision':'local:new','ready_to_close':True,'two_jaw_geometry_verified':True},
           'grasp_candidate':True,'lift_path_reviewed':True}
    assessment={'revisions':{'d415':'global:new','d435':'local:new'},'target_still_applicable':True,
                'grasp_ready':True,'concrete_blockers':[],'reason':'Mock actual image assessment'}
    prepared=w.prepare_bundle(tmp_path/'new',skill=skill,parent_bundle_id='parent',snapshot=snapshot,assessment=assessment,facts=facts)
    assert prepared['phase']==phase and not prepared['executed']
    h=Mock(return_value={'status':'unknown'});monkeypatch.setattr(w,'hardware',h)
    with patch.dict(sys.modules,{'runner':SimpleNamespace(apply_environment=lambda *a:None)}):
        dry=w.run('new',skill)
        assert dry['status']=='validated_not_executed' and dry['hardware_calls']==0
        h.assert_not_called()
        assert w.run('new',skill,execute=True)['status']=='unknown'
        assert w.run('new',skill,execute=True)['status']=='unknown'
        h.assert_called_once()
    (tmp_path/'new/continuation.json').write_text('{}')
    with pytest.raises(ValueError,match='hash'):w.load(tmp_path/'new',skill)


def test_old_candidate_cannot_silently_continue_after_face_geometry_revision():
    w=worker()
    with pytest.raises(ValueError,match='grasp_geometry_revision_changed'):
        w.require_face_aligned_candidate({'strategy':'top_down','yaw_variant_deg':0})
    w.require_face_aligned_candidate({'face_alignment':{'policy':'opposing_box_faces_v2'}})


def test_alignment_duration_uses_matching_approved_record_not_old_bundle_id():
    w=worker()
    assert w.alignment_motion_seconds({})==8
    stage={'reference_reconciled':True,'stage_token':'exact'}
    with patch.object(w,'read',return_value={'motion_seconds_override':16}),patch.object(w,'digest',return_value='exact'):
        assert w.alignment_motion_seconds(stage)==16
    with patch.object(w,'read',return_value={'motion_seconds_override':16}),patch.object(w,'digest',return_value='changed'):
        with pytest.raises(ValueError,match='version_changed'):w.alignment_motion_seconds(stage)


def test_preparation_rejection_returns_collision_evidence_to_agent(tmp_path):
    w=worker();data={'passed':False,'contacts':[['finger','cube']],'checked':173,'motion_commands':0}
    (tmp_path/'runtime_correction_corridor.json').write_text(json.dumps(data))
    r=w.preparation_rejection(tmp_path,RuntimeError('actual_bound_correction_corridor_collision'))
    assert r['status']=='rejected' and r['collision_evidence']==data
    assert r['hardware_commands']==0 and r['task_terminal'] is False
    assert json.loads((tmp_path/'rejection.json').read_text())==r
