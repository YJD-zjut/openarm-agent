"""Deterministic entry points for the existing MCP tool, not a task scheduler.

Codex selects each skill. No model calls or automatic motion in this module.
"""
import json,sys,time
from pathlib import Path
from uuid import uuid4
ROOT=Path(__file__).resolve().parents[3];A=ROOT/'integrations/codex_openarm_mcp'
BASE=A/'runtime/skills'


def candidate_recovery(preview,requested,report,previously_checked=()):
    """Expose search coverage, not a new decider or motion admission."""
    from collections import Counter
    requested_ids={c['candidate_id'] for c in report.get('candidates',[]) if c.get('candidate_id') and c.get('result',{}).get('error')!='search_budget_exhausted' and not c.get('result',{}).get('planning_request_unconfirmed')}
    if not report.get('search') and not requested_ids:requested_ids={c['candidate_id'] for c in requested if c.get('candidate_id')}
    requested_ids.update(previously_checked)
    remaining=[{k:c.get(k) for k in ('candidate_id','strategy','pose_estimate_kind','approach_tilt_deg','approach_azimuth_deg','tool_roll_deg','yaw_variant_deg')}
               for c in preview.get('candidates',[]) if c.get('candidate_id') not in requested_ids]
    rows=report.get('candidates',[])
    return {'task_terminal':False,'search_exhausted':not remaining,
            'budget_exhausted':report.get('search',{}).get('budget_exhausted',False),
            'checked_count':len(requested_ids),'unsubmitted_count':len(remaining),'unsubmitted_candidates':remaining,
            'cumulative_submitted_count':len(requested_ids),
            'available_rgbd_cameras':preview.get('available_rgbd_cameras',[]),
            'deferred_candidates':report.get('search',{}).get('deferred',[]),
            'failure_counts':dict(Counter(r.get('result',{}).get('error','unknown') for r in rows)),
            'failed_stage_counts':dict(Counter(r.get('result',{}).get('failed_stage','unknown') for r in rows)),
            'meaning':'Only submitted candidates were checked; no global infeasibility proof. Model chooses recovery; no motion is authorized.',
            'next_step':'Use this coverage and the current evidence to choose unsubmitted candidates in a batch, another usable camera/strategy or a justified new observation. Do not repeat failed candidate IDs on unchanged inputs. Stop only with a concrete exhausted/blocked reason; do not demand user coordinates or treat unverified calibration as newly measured accuracy.'}


def comparison_receipt(report, out):
    search = report.get('search', {})
    reason = report.get('error')
    if search.get('planning_request_unconfirmed'):
        reason = 'planning_request_unconfirmed'
    if report.get('bundle_id') or report.get('success'):
        reason = 'unexpected_comparison_bundle'
    return dict(status='rejected' if reason else 'compared', failure_reason=reason,
                execution_authorized=False, hardware_commands=0, artifacts=str(out),
                budget_exhausted=search.get('budget_exhausted',False),
                comparisons=[] if reason else report.get('comparisons',[]),
                checked=[dict(id=c['candidate_id'],error=c['result'].get('error'),
                              failed_stage=c['result'].get('failed_stage'))
                         for c in report.get('candidates',[])],
                scope='Planning only. No executable bundle. Missing IDs are unevaluated or duplicates.')


def prepare(payload):
    # Bootstrap ROS before this function's imports: main applies an existing
    # parent's verified environment or the original fixed ROS setup subprocess.
    import rclpy
    from controllers.serial_chain_kinematics import SerialChainKinematics
    from task_runtime.runtime_reader import PassiveRuntimeReader
    from task_runtime.moveit_port import MoveItPlanningPort
    from scene.ros_backend import MoveItSceneBackend
    from scene.manager import SceneManager
    from openarm_mcp.stage_evidence import StageEvidence
    from openarm_mcp.task_evidence import bind
    from observation_pose import prepare_bundle
    if not payload.get('allow_scene_update'):raise ValueError('armed_preparation_required_for_production_scene_checks')
    skill=payload['skill'];snap=payload['snapshot'];stage=StageEvidence().current(snap)
    if skill not in ('move_to_observation_pose','approach'):raise ValueError('unsupported_task_preparation')
    if payload['assessment'].get('target_still_applicable') is not True:raise ValueError('target_review_required')
    if payload['assessment'].get('revisions')!={c:f.get('revision') for c,f in snap['frames'].items()}:raise ValueError('assessment_revision_mismatch')
    from openarm_mcp.recovery import observation_reference
    if skill=='move_to_observation_pose':
        frame=snap['frames'].get('d415',{})
        if (not observation_reference(stage) or not frame.get('valid')
            or frame.get('source')!='robot_bridge' or not frame.get('revision')
            or frame['revision']!=payload['catalog']['revisions'].get('d415')):
            raise ValueError('observation_reference_unavailable')
    out=A/'runtime/preparation'/('task_'+uuid4().hex);out.mkdir(parents=True)
    (out/'input.json').write_text(json.dumps(payload,indent=2));start=time.monotonic()
    if skill=='approach':
        preview=payload['preview'];candidate=payload['candidate']
        for name,data in [('snapshot',{'snapshot':snap}),('preview',preview),('local_task_context',payload['catalog']),
                ('proposal_parameters',{'compare_only':payload.get('compare_only',False),'strategy':candidate['strategy'],'search_mode':payload.get('search_mode','representative'),'search_budget_seconds':payload.get('search_budget_seconds',90),'search_scope':payload.get('search_scope','selected'),'task_constraints':payload.get('task_constraints',{}),'preferred_candidate_ids':payload.get('preferred_candidate_ids',[])}),('selection',{'requested':payload.get('candidates',[candidate])})]:
            (out/(name+'.json')).write_text(json.dumps(data,indent=2))
        from grasp_preparation import prepare as original_prepare
        report=original_prepare(out)
        if payload.get('compare_only'):
            return comparison_receipt(report,out)
        from openarm_mcp.candidate_scope import permitted
        scoped_preview={**preview,'candidates':[c for c in preview['candidates'] if permitted(c,payload.get('task_constraints',{}))]}
        if payload.get('search_scope','selected')=='selected':
            selected_ids={c['candidate_id'] for c in payload.get('candidates',[candidate])}
            scoped_preview['candidates']=[c for c in scoped_preview['candidates'] if c['candidate_id'] in selected_ids]
        if not report.get('success'):return {'status':'rejected','failure_reason':report.get('error') or 'candidate_preparation_failed',
            'recovery':candidate_recovery(scoped_preview,payload.get('candidates',[candidate]),report),
            'search':report.get('search'),
            'checked_candidate_ids':[c.get('candidate_id') for c in report.get('candidates',[]) if c.get('result',{}).get('error')!='search_budget_exhausted' and not c.get('result',{}).get('planning_request_unconfirmed')],
            'duplicate_candidate_ids':[payload.get('candidates',[candidate])[d['index']]['candidate_id'] for d in report.get('search',{}).get('duplicates',[])],
            'candidate_results':[{'candidate_index':c['candidate_index'],'pose_estimate_kind':c['pose_estimate_kind'],
                'result':{k:c['result'].get(k) for k in ('status','error','failed_stage','preparation_seconds')},
                'contacts':c['result'].get('evidence',{}).get('contacts',[])} for c in report.get('candidates',[])],
            'artifacts':str(out),'next_step':'Continue this task using recovery coverage; a failed submitted batch is not all-candidate failure. No motion was sent.',
            'seconds':time.monotonic()-start,'hardware_commands':0}
        directory=BASE/report['bundle_id'];bind(directory,payload['snapshot_reference'],preview)
        manifest=json.loads((directory/'bundle.json').read_text())
        return {'status':'prepared','nominal_finger_table':report.get('nominal_finger_table'),
            'checked':[dict(id=c['candidate_id'], error=c['result'].get('error'),
                            failed_stage=c['result'].get('failed_stage')) for c in report['candidates']],
            'result':{'bundle_id':directory.name,'skill':skill,'phase':'prepared',
            'source_phase':stage['phase'],'stage_token':stage['stage_token'],'evidence':manifest['evidence'],'executed':False},
            'artifacts':str(out),'seconds':time.monotonic()-start,'hardware_commands':0,
            'next_step':'Review nominal_finger_table and uncertainties. Only execute_skill if justified; use fresh post-motion evidence.'}
    model=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right');rclpy.init();node=rclpy.create_node('codex_task_pose_preparation');reader=None
    try:
        reader=PassiveRuntimeReader(node,model,ROOT/'generated/stage3_gripper_measured_start_v2_20261130/staging/manifest.json',root=ROOT,bus='can0',read_timeout_s=4.)
        current=reader();backend=MoveItSceneBackend(node,timeout_sec=4.)
        protected=json.loads((ROOT/'config/scene/measured_20261130.json').read_text())['protected'];scene=backend.read()
        ids={o['id'] for o in scene['world']['collision_objects']}|{a['object']['id'] for a in scene['robot_state']['attached_collision_objects']}
        diff={'is_diff':True,'robot_state':{'is_diff':True,'attached_collision_objects':[]},'world':{'collision_objects':[]}}
        for oid,item in protected.items():
            if oid not in ids:
                diff['world']['collision_objects' ].append(item['value']) if item['location']=='world' else diff['robot_state']['attached_collision_objects'].append(item['value'])
        if diff['world']['collision_objects'] or diff['robot_state']['attached_collision_objects']:
            if not backend.apply(diff):raise ValueError('protected_scene_restore_failed')
        SceneManager(backend,out/'scene_state.json',protected)._check_protected(backend.read())
        settings=dict(motion_seconds=8,opening_target_m=.044,opening_samples=33,joint_goal_tolerance_rad=.00001,
            allowed_planning_time_s=10.,planning_attempts=10,velocity_scaling=.15,acceleration_scaling=.1,
            collision_sample_spacing_rad=.01,service_timeout_s=4.,planning_timeout_s=25.,opening_duration_s=3.,opening_steps=20)
        port=MoveItPlanningPort(node,model,out/'plans',settings)
        catalog=payload['catalog']
        from basic_actions import attached_right
        if stage['phase']=='general' and attached_right(backend.read()):
            raise ValueError('free_view_scene_attachment_conflict')
        bundle=BASE/('observation_pose_'+uuid4().hex)
        result=prepare_bundle(bundle,catalog=catalog,state={'robot':current},port=port)
        if result.get('status')!='succeeded':return {**result,'status':'rejected','hardware_commands':0,'seconds':time.monotonic()-start,'artifacts':str(out)}
        bind(bundle,payload['snapshot_reference'])
        return {'status':'prepared','result':{**result,'phase':stage['phase'],'stage_token':stage['stage_token'],'evidence':{'observation_reference_available':True}},
                'seconds':time.monotonic()-start,'hardware_commands':0,'artifacts':str(out),
                'next_step':'Review the planned pose. Execution is optional.'}
    finally:
        if reader:reader.close()
        node.destroy_node();rclpy.shutdown()
