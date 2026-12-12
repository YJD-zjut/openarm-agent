"""Observation-stage provenance and graph projection. Mock filesystem, no robot."""
import hashlib
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from openarm_mcp.snapshot_store import SnapshotStore
from openarm_mcp.skill_reader import SkillReader,valid_parameters
from openarm_mcp import stage_evidence as se
from openarm_mcp.skill_execution import schema,SkillExecution


def frame(camera='d415',stamp=20):
 return {'source':'robot_bridge','camera_name':camera,'valid':True,'revision':camera+':r',
         'depth_bytes':b'fixture','components':{'image':{'received_unix_ns':stamp},'intrinsics':{},'joint_state':{'fixture':True}}}


def catalog(phase='global',camera='d415',visible=True):
 store=SnapshotStore();f=frame(camera);f['components']['intrinsics']={'valid':True};sid=store.put({camera:f})
 stage=SimpleNamespace(current=lambda snap:{'phase':phase,'evidence':{},'stage_token':'t' if phase!='global' else None,'stage_origin':'Mock confirmed receipt' if phase!='global' else 'no_receipt'})
 reader=SkillReader(store,stage_evidence=stage)
 result=reader.call('get_available_skills',{'snapshot_id':sid,'task_goal':'pick red cube','target_assessment':{'camera_name':camera,'revision':f['revision'],'target_visible':visible,'reason':'Mock image assessment'}})
 return reader,result


def test_global_visible_target_exposes_and_validates_original_observation_contract():
 reader,b=catalog();s=next(x for x in b['skills'] if x['name']=='move_to_observation_pose')
 assert s['available'] and s['evidence_supported']
 assert valid_parameters('move_to_observation_pose',{'pose_id':'e08_right_observation'})
 assert not valid_parameters('move_to_observation_pose',{'pose_id':'arbitrary'})
 assert reader.call('validate_skill_proposal',{'snapshot_id':b['snapshot_id'],'state_version':b['state_version'],'source':'robot_bridge','revisions':b['revisions'],'skill':'move_to_observation_pose','parameters':{'pose_id':'e08_right_observation'}})['accepted']
 assert not next(x for x in b['skills'] if x['name']=='prepare_grasp')['available']


def test_camera_visibility_alone_never_enters_local_phase():
 _,b=catalog(camera='d435');assert b['phase']=='global'
 assert not next(x for x in b['skills'] if x['name']=='prepare_grasp')['available']


@pytest.mark.parametrize('camera,visible,allowed',[('d435',True,True),('d435',False,False),('d415',True,False)])
def test_local_requires_confirmed_arrival_and_wrist_target(camera,visible,allowed):
 _,b=catalog('local',camera,visible)
 assert next(x for x in b['skills'] if x['name']=='prepare_grasp')['available']==allowed
 assert b['state_version'].endswith(':t')


def test_approached_receipt_does_not_reset_to_global_or_repeat_observation_motion():
 _,b=catalog('approached','d435',True)
 assert b['phase']=='approached'
 assert not next(x for x in b['skills'] if x['name']=='move_to_observation_pose')['available']
 assert next(x for x in b['skills'] if x['name']=='prepare_grasp')['available']


@pytest.fixture
def receipts(tmp_path,monkeypatch):
 base=tmp_path/'runtime/skills';directory=base/'sample';(directory/'execution').mkdir(parents=True)
 receipt=tmp_path/'runtime/observation_stage.json';retained=tmp_path/'retained.json'
 config=tmp_path/'generated/stage3_gripper_measured_start_v2_20261130/staging/manifest.json';config.parent.mkdir(parents=True);config.write_text(json.dumps({'library':'/fixture.so'}))
 result=directory/'execution/result.json';result.write_text(json.dumps({'success':True,'arrival':{'arrived':True}}))
 (directory/'bundle.json').write_text(json.dumps({'skill':'move_to_observation_pose','driver_pid':123,'source':'current_robot_planning','replay':False}))
 retained.write_text(json.dumps({'driver_pid':123,'wire_q':[0]*7}))
 r={'skill':'move_to_observation_pose','source':'original_guarded_executor','bundle_id':'sample','driver_pid':123,'completed_unix_ns':10,
    'result_sha256':hashlib.sha256(result.read_bytes()).hexdigest(),'retained_sha256':hashlib.sha256(retained.read_bytes()).hexdigest()}
 receipt.write_text(json.dumps(r))
 for k,v in [('GENERAL',tmp_path/'general_operation.json'),('ROOT',tmp_path),('BASE',base),('RECEIPT',receipt),('RETAINED',retained)]:monkeypatch.setattr(se,k,v)
 original=Path.read_text
 def read(path,*args,**kwargs):
  if str(path)=='/proc/123/maps':return '/fixture.so'
  return original(path,*args,**kwargs)
 monkeypatch.setattr(Path,'read_text',read)
 return receipt,retained,result,directory


def test_valid_current_driver_receipt_and_new_image_enters_local(receipts):
 b=se.StageEvidence().current({'frames':{'d435':frame('d435')}})
 assert b['phase']=='local' and b['evidence']['observation_pose_arrived']


@pytest.mark.parametrize('damage',['retained','result','old_image','replay','driver','no_receipt','malformed'])
def test_bad_or_stale_receipt_never_promotes_stage(receipts,damage):
 receipt,retained,result,directory=receipts;snap={'frames':{'d435':frame('d435')}}
 if damage=='retained':retained.write_text('{}')
 if damage=='result':result.write_text('{}')
 if damage=='old_image':snap['frames']['d435']['components']['image']['received_unix_ns']=9
 if damage=='replay':snap['frames']['d435']['source']='replay'
 if damage=='driver':
  x=json.loads(retained.read_text());x['driver_pid']=999;retained.write_text(json.dumps(x))
 if damage=='no_receipt':receipt.unlink()
 if damage=='malformed':receipt.write_text('[]')
 assert se.StageEvidence().current(snap)['phase']=='global'


def test_observation_execution_uses_only_fixed_runner_and_remains_disarmed():
 assert 'move_to_observation_pose' in schema()['properties']['skill']['enum']
 with patch('openarm_mcp.skill_execution.subprocess.run',return_value=SimpleNamespace(returncode=0,stdout='{"status":"rejected"}')) as run:
  SkillExecution().call({'skill':'move_to_observation_pose','bundle_id':'fixture'})
 assert '--execute' not in run.call_args.args[0]
 assert run.call_args.args[0][3]=='move_to_observation_pose'


def observation_worker():
 root=Path(__file__).resolve().parents[3]
 from openarm_mcp.skill_reader import preload_contracts
 preload_contracts()
 p=root/'integrations/codex_openarm_mcp/execution_worker/observation_pose.py'
 spec=importlib.util.spec_from_file_location('observation_worker_test',p)
 m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m


def test_program_observation_bundle_plans_new_path_and_never_replays_source_trajectory(tmp_path,monkeypatch):
 from unittest.mock import Mock
 monkeypatch.setattr('openarm_mcp.stage_evidence.StageEvidence.current',lambda self,*a:{'phase':'global'})
 w=observation_worker();monkeypatch.setattr(w,'ROOT',tmp_path)
 goal=[[1,0,0,.1],[0,1,0,.2],[0,0,1,.4],[0,0,0,1]]
 reference={'kind':'fixture recorded observation goal only'}
 monkeypatch.setattr(w,'reference_goal',lambda:(goal,reference))
 old=tmp_path/'original_port_new_plan';old.mkdir()
 files={'plan':{'planning_only':True},'goal':{'key_tcp_poses':{'target':goal}},'review':{'target_revision':'d415:new'}}
 for k,v in files.items():(old/(k+'.json')).write_text(json.dumps(v))
 port=Mock();port._prepare_pose.return_value={'status':'succeeded','bundle':{k:str(old/(k+'.json')) for k in files},'evidence':{'checked':15}}
 state={'robot':{'driver_pid':123,'actual_q':[0]*7,'wire_q':[.001]*7,'controllers':{'right_forward_position_controller':'active','right_joint_trajectory_controller':'inactive'}}}
 c={'source':'robot_bridge','phase':'global','cache_expired':False,'skills':[{'name':'move_to_observation_pose','available':True}],'revisions':{'d415':'d415:new'},'task_context':{'evidence':{'observation_reference_available':True}}}
 directory=tmp_path/'integrations/codex_openarm_mcp/runtime/skills/new_observe'
 r=w.prepare_bundle(directory,catalog=c,state=state,port=port)
 port._prepare_pose.assert_called_once_with(state,goal,'d415:new')
 assert not r['executed'] and r['gripper_commands']==0
 manifest=json.loads((directory/'bundle.json').read_text())
 assert manifest['skill']=='move_to_observation_pose' and manifest['pose_reference']==reference
 assert not manifest.get('opening_preparation')
 assert 'API_KEY' not in json.loads((directory/'ros_environment.json').read_text())


def test_original_observation_planning_failure_cannot_create_execution_bundle(tmp_path,monkeypatch):
 from unittest.mock import Mock
 monkeypatch.setattr('openarm_mcp.stage_evidence.StageEvidence.current',lambda self,*a:{'phase':'global'})
 w=observation_worker();monkeypatch.setattr(w,'ROOT',tmp_path);monkeypatch.setattr(w,'reference_goal',lambda:([],{}))
 port=Mock();port._prepare_pose.return_value={'status':'failed','error':'path_collision'}
 directory=tmp_path/'integrations/codex_openarm_mcp/runtime/skills/no_plan'
 c={'source':'robot_bridge','phase':'global','cache_expired':False,'skills':[{'name':'move_to_observation_pose','available':True}],'revisions':{'d415':'r'},'task_context':{'evidence':{'observation_reference_available':True}}}
 assert w.prepare_bundle(directory,catalog=c,state={'robot':{'driver_pid':99}},port=port)['error']=='path_collision'
 assert not directory.exists()


def test_pre_observation_or_invisible_wrist_never_admits_armed_approach(monkeypatch):
 w=observation_worker()
 monkeypatch.setattr(se.StageEvidence,'current',lambda self:{'phase':'global','stage_token':None})
 with pytest.raises(ValueError,match='confirmed_observation'):
  w.require_local_preparation({})
 monkeypatch.setattr(se.StageEvidence,'current',lambda self:{'phase':'local','stage_token':'token'})
 context={'observation_stage_token':'token','camera_name':'d435','revision':'local:new','evidence':{'local_target_visible':False}}
 with pytest.raises(ValueError):w.require_local_preparation({'preparation_context':context})
 context['evidence']['local_target_visible']=True
 w.require_local_preparation({'preparation_context':context})


def test_old_snapshot_cannot_repeat_observation_motion_after_confirmed_arrival(receipts):
 b=se.StageEvidence().current({'frames':{'d435':frame('d435',stamp=9)}})
 assert b['snapshot_incompatible']
 store=SnapshotStore();f=frame('d415',stamp=9);sid=store.put({'d415':f});reader=SkillReader(store)
 catalog=reader.call('get_available_skills',{'snapshot_id':sid,'task_goal':'pick','target_assessment':{'camera_name':'d415','revision':'d415:r','target_visible':True,'reason':'Mock previous image'}})
 assert not any(s['available'] for s in catalog['skills'])
 r=reader.call('validate_skill_proposal',{'snapshot_id':sid,'state_version':catalog['state_version'],'revisions':catalog['revisions'],'source':'robot_bridge','skill':'move_to_observation_pose','parameters':{'pose_id':'e08_right_observation'}})
 assert not r['accepted'] and 'observation_predates_confirmed_execution' in r['rejection_reasons']


@pytest.mark.parametrize('damage',['false_success','false_arrival','replay_receipt','dead_driver'])
def test_unconfirmed_execution_or_dead_driver_never_advances(receipts,monkeypatch,damage):
 receipt,retained,result,directory=receipts
 if damage in ('false_success','false_arrival'):
  data=json.loads(result.read_text())
  if damage=='false_success':data['success']=False
  else:data['arrival']['arrived']=False
  result.write_text(json.dumps(data));r=json.loads(receipt.read_text());r['result_sha256']=hashlib.sha256(result.read_bytes()).hexdigest();receipt.write_text(json.dumps(r))
 if damage=='replay_receipt':
  r=json.loads(receipt.read_text());r['source']='replay';receipt.write_text(json.dumps(r))
 if damage=='dead_driver':
  original=Path.read_text
  def read(path,*args,**kwargs):
   if str(path)=='/proc/123/maps':raise FileNotFoundError()
   return original(path,*args,**kwargs)
  monkeypatch.setattr(Path,'read_text',read)
 assert se.StageEvidence().current({'frames':{'d435':frame('d435')}})['phase']=='global'


def test_observation_reference_is_exact_and_never_opens_gripper(tmp_path,monkeypatch):
 w=observation_worker();goal=[[1,0],[0,1]];ref={'source':'Mock encoder FK reference'}
 monkeypatch.setattr(w,'reference_goal',lambda:(goal,ref))
 path=tmp_path/'goal.json';path.write_text(json.dumps({'key_tcp_poses':{'target':goal}}))
 m={'pose_id':'e08_right_observation','pose_reference':ref,'goal_key':'target'}
 w.validate_reference(m,{'goal':path})
 with pytest.raises(ValueError,match='must_not_open'):w.validate_reference({**m,'opening_preparation':True},{'goal':path})
 with pytest.raises(ValueError,match='reference_mismatch'):w.validate_reference({**m,'pose_id':'other'},{'goal':path})


def test_guarded_worker_routes_observation_success_to_receipt_without_grasp_stage(tmp_path,monkeypatch):
 monkeypatch.setattr(se.StageEvidence,"current",lambda self:{"phase":"global","stage_token":None})
 import sys
 from unittest.mock import Mock
 from openarm_mcp.skill_reader import preload_contracts
 preload_contracts()
 root=Path(__file__).resolve().parents[3];p=root/'integrations/codex_openarm_mcp/execution_worker/runner.py'
 s=importlib.util.spec_from_file_location('observation_dispatch_fixture',p);w=importlib.util.module_from_spec(s);s.loader.exec_module(w)
 directory=tmp_path/'observation';directory.mkdir()
 files={'plan':{},'goal':{},'review':{'target_revision':'r'}}
 for k,v in files.items():(directory/(k+'.json')).write_text(json.dumps(v))
 manifest={'skill':'move_to_observation_pose','pose_id':'e08_right_observation','source':'current_robot_planning','replay':False,'phase':'global','evidence':{'observation_reference_available':True},'driver_pid':123,'revision':'r','sha256':{k:hashlib.sha256((directory/(k+'.json')).read_bytes()).hexdigest() for k in files}}
 (directory/'bundle.json').write_text(json.dumps(manifest))
 receipt=Mock(return_value={'fixture':True});require=Mock(side_effect=AssertionError('Observation must not require prior local stage'))
 monkeypatch.setattr(w,'BASE',tmp_path)
 monkeypatch.setitem(sys.modules,'observation_pose',SimpleNamespace(validate_reference=lambda *args:None,write_receipt=receipt,require_local_preparation=require))
 monkeypatch.setitem(sys.modules,'execute_moveit_then_pose6d',SimpleNamespace(validate_files=lambda args:(None,{})))
 def command(argv,**kwargs):
  assert argv[1].endswith('execute_moveit_then_pose6d.py')
  (directory/'execution/result.json').write_text(json.dumps({'success':True,'arrival':{'arrived':True}}))
  return SimpleNamespace(returncode=0)
 r=w.run('observation','move_to_observation_pose',execute=True,command=command)
 assert r['status']=='succeeded' and r['motion_completed'] and not r['task_success']
 receipt.assert_called_once();require.assert_not_called()


def test_actual_sdk_disarmed_observation_tool_rejects_missing_bundle():
 import asyncio,sys
 from mcp import ClientSession,StdioServerParameters
 from mcp.client.stdio import stdio_client
 async def scenario():
  async with stdio_client(StdioServerParameters(command=sys.executable,args=['-I','-B','-m','openarm_mcp.server','--skill-execution'])) as io:
   async with ClientSession(*io) as s:
    await s.initialize();catalog=await s.list_tools()
    tool=next(t for t in catalog.tools if t.name=='execute_skill')
    assert 'move_to_observation_pose' in tool.input_schema['properties']['skill']['enum']
    r=await s.call_tool('execute_skill',{'skill':'move_to_observation_pose','bundle_id':'missing_observation_acceptance_bundle'})
    assert r.is_error and not r.structured_content['mcp_execution_armed']
    assert not r.structured_content['motion_completed']
 asyncio.run(scenario())


def test_same_driver_untracked_reference_change_is_unknown_not_new_global_task(receipts):
 _,retained,_,_=receipts
 x=json.loads(retained.read_text());x['wire_q'][0]=.1;retained.write_text(json.dumps(x))
 b=se.StageEvidence().current({'frames':{'d435':frame('d435')}})
 assert b['phase']=='unknown'
 store=SnapshotStore();f=frame('d415');sid=store.put({'d415':f});reader=SkillReader(store)
 c=reader.call('get_available_skills',{'snapshot_id':sid})
 assert [s['name'] for s in c['skills'] if s['available']]==['observe_global','observe_local','stop']


def test_old_analysis_proposal_cannot_skip_actual_observation_stage(monkeypatch):
 w=observation_worker()
 monkeypatch.setattr(se.StageEvidence,'current',lambda self:{'phase':'global','stage_token':None})
 with pytest.raises(ValueError,match='confirmed_observation'):
  w.require_local_preparation({'preparation_context':{'evidence':{'local_target_visible':True},'camera_name':'d435','revision':'old','analysis_usable':True}})


def test_interrupted_publications_override_older_success_receipt(receipts,monkeypatch,tmp_path):
 receipt,retained,result,directory=receipts
 failed=directory.parent/'failed'/'execution';failed.mkdir(parents=True)
 path=failed/'result.json';path.write_text(json.dumps({'status':'aborted','evidence':{'CAN_sends':0}}))
 marker=tmp_path/'interrupted_motion.json';marker.write_text(json.dumps({'driver_pid':123,'bundle_id':'failed',
     'motion_last_wall_ns':20,'result_sha256':hashlib.sha256(path.read_bytes()).hexdigest()}))
 monkeypatch.setattr(se,'INTERRUPTED',marker)
 b=se.StageEvidence().current()
 assert b['phase']=='unknown' and b['requires_reference_reconciliation']
 assert b['last_successful_receipt']['bundle_id']=='sample'


def test_reconciled_interruption_is_not_an_arrival_and_rejects_old_snapshot(receipts,monkeypatch,tmp_path):
 receipt,retained,result,directory=receipts;failed=directory.parent/'failed'/'execution';failed.mkdir(parents=True)
 path=failed/'result.json';path.write_text(json.dumps({'status':'aborted'}))
 marker=tmp_path/'interrupted.json';marker.write_text(json.dumps({'driver_pid':123,'bundle_id':'failed','skill':'visual_align','motion_last_wall_ns':20,'result_sha256':hashlib.sha256(path.read_bytes()).hexdigest()}))
 reconciliation=tmp_path/'reconciliation.json';reconciliation.write_text(json.dumps({'source':'operator_approved_interrupted_reference_reconciliation','driver_pid':123,'interrupted_bundle_id':'failed','interrupted_marker_sha256':hashlib.sha256(marker.read_bytes()).hexdigest(),'retained_sha256':hashlib.sha256(retained.read_bytes()).hexdigest(),'applied_unix_ns':30}))
 monkeypatch.setattr(se,'INTERRUPTED',marker);monkeypatch.setattr(se,'RECONCILIATION',reconciliation)
 b=se.StageEvidence().current();assert b['phase']=='interrupted' and b['reference_reconciled']
 assert not b['receipt']['completed'] and not b['evidence'].get('alignment_arrived')
 b=se.StageEvidence().current({'frames':{'d435':{'components':{'image':{'received_unix_ns':29}}}}})
 assert b['phase']=='unknown' and b['snapshot_incompatible']
 retained.write_text(json.dumps({'driver_pid':123,'wire_q':[1]*7}))
 assert se.StageEvidence().current()['phase']=='unknown'


def test_retreat_receipt_enters_local_without_claiming_fixed_observation_pose(receipts):
 receipt,retained,result,directory=receipts
 manifest=json.loads((directory/'bundle.json').read_text());manifest['skill']='retreat_for_observation'
 (directory/'bundle.json').write_text(json.dumps(manifest))
 r=json.loads(receipt.read_text());r['skill']='retreat_for_observation';receipt.write_text(json.dumps(r))
 state=se.StageEvidence().current({'frames':{'d435':frame('d435')}})
 assert state['phase']=='local'
 assert state['evidence']['observation_recovery_arrived'] is True
 assert state['evidence']['observation_pose_arrived'] is False
 d=json.loads(result.read_text());d['arrival']['arrived']=False;result.write_text(json.dumps(d))
 r['result_sha256']=hashlib.sha256(result.read_bytes()).hexdigest();receipt.write_text(json.dumps(r))
 assert se.StageEvidence().current()['phase']=='global'
