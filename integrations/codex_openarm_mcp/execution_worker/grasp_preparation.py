"""Finite original full preparation on a freshly refreshed Codex proposal. No actuation."""
import hashlib,json,shutil,sys,time
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[3];ADAPTER=ROOT/'integrations/codex_openarm_mcp'
sys.path[:0]=[str(ROOT/'src'),str(ADAPTER/'src'),str(ADAPTER/'execution_worker')]
from controllers.serial_chain_kinematics import SerialChainKinematics
from task_runtime.runtime_reader import PassiveRuntimeReader
from task_runtime.moveit_port import MoveItPlanningPort
from scene.ros_backend import MoveItSceneBackend
from scene.target_box import commissioned_cube
from scene.manager import SceneManager
from openarm_mcp.grasp_preview import GraspPreview
from openarm_mcp.snapshot_store import SnapshotStore
from opening_preparation import bind,retained_handoff_required
from openarm_mcp.stage_evidence import StageEvidence
OUT=ADAPTER/'acceptance/new_trial_20261202_1504/opening_full_preparation'


def selected_candidates(geometry, preview, config, tcp, selection):
 keys=('strategy','yaw_variant_deg','approach_tilt_deg','approach_azimuth_deg','tool_roll_deg')
 rows=[];generated={}
 requests=([(f'requested_{i}',c) for i,c in enumerate(selection['requested'])] if 'requested' in selection
           else [(role,selection.get(role)) for role in ('preferred','backup')])
 for role,requested in requests:
  if requested is None:continue
  # Older previews omitted the raw label when support fitting was rejected.
  # Only infer raw when no support candidate could have been generated.
  kind=requested.get('pose_estimate_kind')
  if kind is None and not preview.get('support_comparison',{}).get('accepted'):kind='raw'
  if kind is None:raise ValueError('selected_pose_estimate_kind_missing')
  if kind=='raw':surface=preview['geometry_evidence']['surface']
  elif kind=='support_constrained' and preview.get('support_comparison',{}).get('accepted'):
   surface=preview['support_comparison']['support_surface']
  else:raise ValueError('selected_pose_estimate_unavailable')
  key=(kind,requested['strategy'])
  if key not in generated:generated[key]=geometry.make_candidates(surface,config,tcp,requested['strategy'])[0]
  candidates=generated[key]
  matches=[c for c in candidates if all(c.get(k)==requested.get(k) for k in keys)]
  if len(matches)!=1:raise ValueError('model_selected_direction_not_uniquely_recovered')
  candidate=dict(matches[0])
  support=preview.get('support_comparison',{})
  if support.get('accepted') is True and support.get('support_surface'):
   candidate['carry_support_geometry']={'surface':support['support_surface'],
       'revision':preview['revision'],'source':'same_frame_observed_support',
       'metrics':support.get('metrics',{}),'original_surface':surface}
  rows.append((role,kind,surface,candidate))
 return rows


def prepare(directory):
 OUT=Path(directory).resolve()
 if not any(OUT.is_relative_to(p.resolve()) for p in (ADAPTER/'acceptance',ADAPTER/'runtime/preparation')):raise ValueError('program_preparation_directory_required')
 import rclpy
 preview=json.loads((OUT/'preview.json').read_text());capture=json.loads((OUT/'snapshot.json').read_text())
 if not preview.get('candidate_generated'):raise RuntimeError('fresh_geometry_not_generated')
 if (preview.get('provenance',{}).get('grasp_geometry_policy')!='opposing_box_faces_v2'
     or preview['provenance'].get('grasp_generator_sha256')!=hashlib.sha256((ROOT/'src/planning/grasp_frames.py').read_bytes()).hexdigest()):
  raise RuntimeError('grasp_geometry_revision_changed; capture a new face-aligned preview before planning')
 stage=StageEvidence().current(capture['snapshot'])
 if stage.get('snapshot_incompatible'):raise RuntimeError('fresh_snapshot_required')
 context=json.loads((OUT/'local_task_context.json').read_text())
 from openarm_mcp.recovery import preparation_context
 recovery=preparation_context(stage,context.get('task_context') or {},capture['snapshot']['snapshot_id'])
 if (context.get('physical_phase',context.get('phase'))!=stage['phase'] or context.get('stage_evidence',{}).get('stage_token')!=stage['stage_token']
     or context.get('snapshot_id')!=capture['snapshot']['snapshot_id']
     or context.get('task_context',{}).get('visual_assessment',{}).get('camera_name')!='d435'
     or context.get('task_context',{}).get('visual_assessment',{}).get('revision')!=capture['snapshot']['frames'].get('d435',{}).get('revision')
     or context.get('task_context',{}).get('evidence',{}).get('local_target_visible') is not True):
  raise RuntimeError('fresh_local_target_assessment_required')
 parameters=json.loads((OUT/'proposal_parameters.json').read_text())
 report={'success':False,'arm_commands':0,'gripper_goals':0,'source_revision':preview['revision'],
  'source':'original_planner_from_current_Codex_tool_proposal','candidates':[],
  'calibration_independently_verified':False,'left_arm_state':'historical_model_assumption'}
 rclpy.init();node=rclpy.create_node('codex_original_complete_grasp_preparation');reader=None
 try:
  model=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right')
  reader=PassiveRuntimeReader(node,model,ROOT/'generated/stage3_gripper_measured_start_v2_20261130/staging/manifest.json',root=ROOT,bus='can0',read_timeout_s=4.)
  current=reader();(OUT/'current_runtime.json').write_text(json.dumps(current,indent=2))
  state={'robot':current,'observation':{'revision':preview['revision']}}
  settings=dict(motion_seconds=8,opening_target_m=.044,opening_samples=33,joint_goal_tolerance_rad=.00001,
    allowed_planning_time_s=10.,planning_attempts=10,velocity_scaling=.15,acceleration_scaling=.1,
    collision_sample_spacing_rad=.01,service_timeout_s=4.,planning_timeout_s=25.,opening_duration_s=3.,opening_steps=20)
  port=MoveItPlanningPort(node,model,OUT/'plans',settings)
  # Observe original calls/results without changing requests or validity rules.
  trace=[];trace_path=OUT/'planning_trace.json';original_plan=port._plan;original_check=port._check_path;original_solve=port._solve
  original_valid=port._valid
  def cached_valid(q,msg):
   if tuple(q)!=tuple(current['actual_q']):return original_valid(q,msg)
   key=(tuple(q),tuple(msg.name),tuple(msg.position));cache=port._search_validity_cache
   if key not in cache:cache[key]=original_valid(q,msg)
   return cache[key]
  port._valid=cached_valid
  def trace_solve(solve,phase,*values):
   began=time.monotonic()
   try:
    result=solve(*values);trace.append({'stage':phase,'status':'succeeded','seconds':time.monotonic()-began})
    trace_path.write_text(json.dumps(trace,indent=2));return result
   except Exception as error:
    trace.append({'stage':phase,'status':'failed','seconds':time.monotonic()-began,'error':str(error)})
    trace_path.write_text(json.dumps(trace,indent=2));raise
  def traced_plan(*values):
   began=time.monotonic();result=original_plan(*values);trace.append({'stage':'to_pregrasp_plan','seconds':time.monotonic()-began,'result':result})
   trace_path.write_text(json.dumps(trace,indent=2));return result
  def traced_check(*values):
   phase='to_pregrasp_dense_check' if sum(r['stage'].endswith('dense_check') for r in trace)==0 else 'final_approach_dense_check'
   began=time.monotonic();result=original_check(*values);trace.append({'stage':phase,'seconds':time.monotonic()-began,'result':result})
   trace_path.write_text(json.dumps(trace,indent=2));return result
  original_final=port._solve_final_approach
  port._plan=traced_plan;port._check_path=traced_check
  port._solve=lambda *values:trace_solve(original_solve,'pregrasp_reference_solve',*values)
  port._solve_final_approach=lambda *values:trace_solve(original_final,'grasp_reference_solve',*values)
  backend=MoveItSceneBackend(node,timeout_sec=4.)
  protected=json.loads((ROOT/'config/scene/measured_20261130.json').read_text())['protected']
  before=backend.read();(OUT/'scene_before.json').write_text(json.dumps(before,indent=2))
  from basic_actions import attached_right
  if stage['phase']=='general' and attached_right(before):
   raise RuntimeError('free_view_scene_attachment_conflict')
  existing={o['id'] for o in before['world']['collision_objects']}|{a['object']['id'] for a in before['robot_state']['attached_collision_objects']}
  missing={k:v for k,v in protected.items() if k not in existing}
  if missing:
   diff={'is_diff':True,'robot_state':{'is_diff':True,'attached_collision_objects':[]},'world':{'collision_objects':[]}}
   for name,item in missing.items():
    diff['world']['collision_objects'].append(item['value']) if item['location']=='world' else diff['robot_state']['attached_collision_objects'].append(item['value'])
   if not backend.apply(diff):raise RuntimeError('measured_static_scene_restore_failed')
  scenes=SceneManager(backend,OUT/'scene_state.json',protected);scenes._check_protected(backend.read())
  generation_started=time.monotonic()
  g=GraspPreview(SnapshotStore());cfg=json.loads((ADAPTER/'acceptance/stage3_6_finite_ik/candidate_bundle.json').read_text())['candidate_generation_config']
  if (OUT/'selection.json').exists():
   selection=json.loads((OUT/'selection.json').read_text())
   candidates=selected_candidates(g,preview,cfg,model.forward(current['actual_q']),selection)
   report['model_selection']=selection
  else:
   surface=preview['geometry_evidence']['surface']
   generated,_=g.make_candidates(surface,cfg,model.forward(current['actual_q']),parameters['strategy'])
   candidates=[('original_prefix','raw',surface,c) for c in generated[:4]]
  from candidate_search import search_levels,duplicate_of,candidate_states
  requested=selection.get('requested',[]) if 'selection' in locals() else []
  descriptors=[{**c,'pose_estimate_kind':kind} for _,kind,_,c in candidates]
  preference_ids=parameters.get('preferred_candidate_ids',[])
  preferred=[i for cid in preference_ids for i,c in enumerate(requested) if c.get('candidate_id')==cid]
  level1,level2=search_levels(descriptors,preferred)
  ordering=level1+level2 if parameters.get('search_mode','representative')!='exhaustive' else list(range(len(candidates)))
  search_config=json.loads((ROOT/'config/grasp_search.json').read_text())
  budget=float(parameters.get('search_budget_seconds',search_config['search_budget_seconds']))

  report['search']={'mode':parameters.get('search_mode','representative'),'total_candidates':len(candidates),
       'deferred':[],'preferred_candidate_ids':preference_ids,'order':ordering,'level1':level1,'level2':level2,
       'budget_seconds':budget,'budget_exhausted':False,'candidate_generation_seconds':time.monotonic()-generation_started,
       'validation_scope':'original candidate preparation; actual-bound execution and carried Lift require later actual feedback',
       'supplemental_generation':{'enabled':bool(search_config['supplemental_generation_enabled'] and parameters.get('search_scope')=='task'),'reason':'default disabled pending physical and scene validation'}}
  search_history=[];evaluated_poses=[];last_object=None;search_started=time.monotonic()
  port.search_deadline=search_started+budget
  def search_indices():
   yield from ordering
   if report['search']['supplemental_generation']['enabled']:
    from constraint_supplement import generate
    from openarm_mcp.candidate_scope import permitted
    for row in generate(list(candidates),model,current['actual_q'],current['wire_q'],cfg,port.search_deadline):
     if not permitted({**row[3],'pose_estimate_kind':row[1]},parameters.get('task_constraints',{})):continue
     index=len(candidates);candidates.append(row)
     descriptors.append({**row[3],'pose_estimate_kind':row[1]})
     requested.append({'candidate_id':f"supplement:{index}"})
     report['search'].setdefault('level3',[]).append(index)
     ordering.append(index)
     yield index
  for index in search_indices():
   if time.monotonic()>=port.search_deadline:
    report['search']['budget_exhausted']=True;break
   role,kind,surface,candidate=candidates[index]
   search_pose={**candidate,'_search_surface':surface}
   duplicate=(duplicate_of(search_pose,evaluated_poses) if parameters.get('search_mode','representative')!='exhaustive' else None)
   if duplicate is not None:
    report['search'].setdefault('duplicates',[]).append({'index':index,'equivalent_checked_index':duplicate});continue
   evaluated_poses.append((index,search_pose))
   trace=[];trace_path=OUT/f'planning_trace_{index}.json'
   obj=commissioned_cube(surface)
   if obj!=last_object:
    from trial_scene import reconcile_previous_target
    reconcile_previous_target(scenes,obj,revision=preview['revision'],current=current,stage=stage,
        preparation_root=ADAPTER/'runtime/preparation',bundle_root=ADAPTER/'runtime/skills')
    scenes.update_world(obj,revision=preview['revision']);last_object=obj
   # Scope repeated validity queries to this exact scene geometry and fixed
   # actual joint/gripper snapshot. No cache survives this preparation call.
   if getattr(port,'_search_scene_key',None)!=json.dumps(obj,sort_keys=True):
    port._search_validity_cache={};port._search_scene_key=json.dumps(obj,sort_keys=True)
   candidate_started=time.monotonic()
   result=port.prepare_grasp_candidate(state,candidate,index)
   if result.get('status')!='succeeded' and trace:
    result={**result,'failed_stage':trace[-1]['stage']}
   result['preparation_seconds']=time.monotonic()-candidate_started
   search_history.append({'candidate':descriptors[index],'result':result})
   report['candidates'].append({'candidate_id':requested[index].get('candidate_id') if requested else None,'candidate_index':index,'selection_role':role,'pose_estimate_kind':kind,'candidate':candidate,'result':result})
   (OUT/'report.json').write_text(json.dumps(report,indent=2));print(index,candidate.get('strategy'),result.get('status'),result.get('error'),flush=True)
   if result.get('planning_request_unconfirmed'):
    report['search']['planning_request_unconfirmed']=True;break
   if result.get('error')=='search_budget_exhausted':
    report['search']['budget_exhausted']=True;break
   if result.get('status')!='succeeded':continue
   prepared=result['bundle']
   from openarm_mcp.table_evidence import TableEvidence
   try:
    clearance=TableEvidence(g,settings['opening_target_m']).paths(
        model,json.loads(Path(prepared['pregrasp']['plan']).read_text()),
        np.loadtxt(prepared['nominal_final_approach_reference'],delimiter=','))
   except (ValueError,KeyError,OSError,IndexError,StopIteration,TypeError,AttributeError):
    clearance={'available':False,'execution_authorized':False}
   metric={**clearance,'candidate_index':index,
       'candidate_id':requested[index].get('candidate_id') if requested else None,
       'pose_estimate_kind':kind,'strategy':candidate.get('strategy')}
   if parameters.get('compare_only'):
    report.setdefault('comparisons',[]).append(metric)
    continue
   report['nominal_finger_table']=metric
   bundle_id='new_hanging_opening_'+str(time.time_ns());directory=ADAPTER/'runtime/skills'/bundle_id;directory.mkdir()
   shutil.copyfile(prepared['nominal_final_approach_reference'],directory/'nominal_final_approach.csv')
   # Look ahead only for the selected candidate; no scene attachment or motion.
   from planning.compensation_aware_reference import bounded_reference
   began=time.monotonic()
   try:
    anchor=np.array(prepared['nominal_grasp_endpoint_rad'])
    support=candidate.get('carry_support_geometry')
    if support:
     normal=np.asarray(support['surface']['normal_base'],float)
     goal=np.array(candidate['key_tcp_poses']['grasp'])
     distance=np.linalg.norm(np.array(candidate['key_tcp_poses']['lift'])[:3,3]-goal[:3,3])
     goal[:3,3]+=distance*normal
     candidate={**candidate,'verification_lift_goal':goal.tolist()}
    lift_goal=candidate.get('verification_lift_goal',candidate['key_tcp_poses']['lift'])
    _,hint=bounded_reference(model,anchor,anchor,np.asarray(lift_goal),
        motion_seconds=.02,start_hold=0.,end_hold=0.)
    candidate={**candidate,'nominal_lift_hint':{'status':'endpoint_reachable',
       'endpoint_rad':hint['endpoint_nominal_rad'],'goal':lift_goal,
       'carried_collision_validated':False,'execution_authorized':False,'elapsed_s':time.monotonic()-began}}
   except (ValueError,KeyError) as error:
    candidate={**candidate,'nominal_lift_hint':{'status':'not_validated','reason':str(error),'execution_authorized':False,'elapsed_s':time.monotonic()-began}}
   for key in ('plan','goal','review'):shutil.copyfile(prepared['pregrasp'][key],directory/(key+'.json'))
   review=json.loads((directory/'review.json').read_text());review.update(request_id=bundle_id,trajectory_and_correction_authorized=True,authorization_source='current user continued supervised trial; original actual-bound checks remain')
   (directory/'review.json').write_text(json.dumps(review,indent=2))
   import os
   allowed={'AMENT_PREFIX_PATH','COLCON_PREFIX_PATH','CMAKE_PREFIX_PATH','LD_LIBRARY_PATH','PYTHONPATH','ROS_DISTRO','ROS_VERSION','ROS_PYTHON_VERSION','ROS_DOMAIN_ID','ROS_LOCALHOST_ONLY','RMW_IMPLEMENTATION'}
   (directory/'ros_environment.json').write_text(json.dumps({k:v for k,v in os.environ.items() if k in allowed},indent=2))
   manifest={'skill':'approach','source':'current_robot_planning','replay':False,'phase':'prepared',
    'evidence':{'current_geometry_ready':True,'path_reviewed':True},'driver_pid':current['driver_pid'],'revision':preview['revision'],
    'goal_key':'target','requires_retained_jtc_handoff':retained_handoff_required(current),
    'planning_controller_state':current['controllers'],
    'task':'new supervised red cube trial; opening and pregrasp only',
    'sha256':{k:hashlib.sha256((directory/(k+'.json')).read_bytes()).hexdigest() for k in ['plan','goal','review','ros_environment']}}
   assessment=context['task_context']['visual_assessment']
   manifest['preparation_context']={'observation_stage_token':stage['stage_token'],'camera_name':'d435',
       'revision':assessment['revision'],'evidence':context['task_context']['evidence']}
   if recovery:manifest['preparation_context']['recovery']=recovery
   (directory/'bundle.json').write_text(json.dumps(manifest,indent=2));bind(directory,prepared,candidate,settings)
   report.update(success=True,bundle_id=bundle_id,opening_preparation_bound=True);break
  report['search'].update(candidate_states=candidate_states(ordering,report['candidates'],report['search'].get('duplicates',[]),level2),checked_count=len(report['candidates']),deferred_count=len(report['search']['deferred']),elapsed_seconds=time.monotonic()-search_started)
  if parameters.get('compare_only'):
   report['search']['candidate_states']={k:('compared' if v=='prepared' else v)
      for k,v in report['search']['candidate_states'].items()}
  report['scene_after']=backend.read()
 except Exception as error:
  report['error']=str(error)
  if str(error)=='search_budget_exhausted' and 'search' in report:report['search']['budget_exhausted']=True
 finally:
  if reader:reader.close()
  node.destroy_node();rclpy.shutdown();(OUT/'report.json').write_text(json.dumps(report,indent=2))
 return report
