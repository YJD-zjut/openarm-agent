"""Read executor receipts, never infer a physical stage from an image or model."""
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[4]
BASE=ROOT/'integrations/codex_openarm_mcp/runtime/skills'
RECEIPT=ROOT/'integrations/codex_openarm_mcp/runtime/observation_stage.json'
RETAINED=ROOT/'generated/j4_terminal_test/last_cartesian_state.json'
INTERRUPTED=ROOT/'integrations/codex_openarm_mcp/runtime/interrupted_motion.json'
RECONCILIATION=ROOT/'integrations/codex_openarm_mcp/runtime/reference_reconciliation.json'
GENERAL=ROOT/'integrations/codex_openarm_mcp/runtime/general_operation.json'


def bounded_json(path):
    if path.is_symlink() or path.stat().st_size>2*1024*1024:
        raise ValueError('invalid_stage_evidence_file')
    result=json.loads(path.read_text())
    if type(result) is not dict:raise ValueError('stage_evidence_object_required')
    return result


def free_view_motion(result):
    """Only an evidenced unladen displacement can supply a new approach reference."""
    return (isinstance(result, dict) and result.get('status') == 'succeeded'
            and result.get('action') == 'move_relative' and result.get('motion_completed') is True
            and result.get('contact_candidate_pending') is False and result.get('release_pending') is False
            and result.get('attached_object_ids_before') == [] and result.get('attached_objects_after') == [])


class StageEvidence:
    def general_record(self,driver_pid=None):
        """Read the existing hash-bound primitive receipt, not an Agent claim."""
        if not GENERAL.exists():return None,None
        marker=bounded_json(GENERAL)
        if driver_pid is not None and marker.get('driver_pid')!=driver_pid:return None,None
        directory=(BASE/marker['bundle_id']).resolve()
        if directory.parent!=BASE.resolve():raise ValueError('invalid_general_bundle')
        if marker.get('status')=='unknown' and not marker.get('result_sha256'):
            return marker,None  # A claimed but interrupted action is not empty.
        result=directory/'result.json'
        if hashlib.sha256(result.read_bytes()).hexdigest()!=marker.get('result_sha256'):
            raise ValueError('general_result_changed')
        recorded=json.loads(result.read_text())
        if type(recorded) is not dict:raise ValueError('invalid_general_result')
        if marker.get('status') in ('reconciled_no_target_motion','reconciled_partial_motion'):
            partial=marker['status']=='reconciled_partial_motion'
            path=directory/'handoff_reconciliation/assessment.json'
            reconciliation=bounded_json(path)
            if (hashlib.sha256(path.read_bytes()).hexdigest()!=marker.get('reconciliation_sha256')
                or reconciliation.get('source')!=('operator_authorized_verified_post_moveit_reference_reconciliation' if partial else 'operator_authorized_verified_pretrajectory_handoff_reconciliation')
                or reconciliation.get('original_result_sha256')!=marker['result_sha256']
                or reconciliation.get('retained_sha256')!=marker['retained_sha256']
                or reconciliation.get('driver_pid')!=marker['driver_pid']
                or reconciliation.get('target_trajectory_started') is not partial
                or reconciliation.get('state_reconciled') is not True):
                raise ValueError('general_reconciliation_invalid')
            return marker,recorded
        if recorded.get('status')!=marker.get('status'):raise ValueError('general_result_status_changed')
        return marker,recorded

    def require_resolved_release(self,driver_pid):
        marker,recorded=self.general_record(driver_pid)
        if marker and (marker.get('release_pending') or (recorded or {}).get('release_pending')):
            raise ValueError('release_scene_reconciliation_required')
        if marker and marker.get('status') not in ('succeeded','reconciled_no_target_motion','reconciled_partial_motion'):
            raise ValueError('general_operation_unconfirmed')

    def general(self,snapshot=None):
        """A basic action invalidates grasp bindings, never fabricates a stage."""
        if not GENERAL.exists():return None
        unknown={'phase':'unknown','evidence':{},'stage_token':None,
                 'stage_origin':'general_action_state_unconfirmed'}
        try:
            marker,recorded=self.general_record()
            retained=bounded_json(RETAINED)
            if marker['driver_pid']!=retained.get('driver_pid'):return None
            # A later observation/arrival receipt is not a verified object
            # release or scene transaction. Do not discard this pending fact.
            if marker.get('release_pending') or (recorded or {}).get('release_pending'):
                return {**unknown,'release_pending':True,
                        'stage_origin':'release_scene_reconciliation_required','general_operation':marker}
            previous=bounded_json(RECEIPT) if RECEIPT.exists() else {}
            if previous.get('completed_unix_ns',0)>marker['started_unix_ns']:return None
            if marker.get('status') not in ('succeeded','reconciled_no_target_motion','reconciled_partial_motion'):return {**unknown,'general_operation':marker}
            if hashlib.sha256(RETAINED.read_bytes()).hexdigest()!=marker['retained_sha256']:raise ValueError('general_reference_changed')
            library=bounded_json(ROOT/'generated/stage3_gripper_measured_start_v2_20261130/staging/manifest.json')['library']
            if library not in (Path('/proc')/str(marker['driver_pid'])/'maps').read_text():return None
            incompatible=bool(snapshot and any(f.get('components',{}).get('image',{}).get('received_unix_ns',0)<=marker['completed_unix_ns'] for f in snapshot['frames'].values()))
            return {'phase':'general','evidence':{'free_view_motion':free_view_motion(recorded),'general_action_completed':marker.get('status')=='succeeded','previous_action_reconciled_without_target_motion':marker.get('status')=='reconciled_no_target_motion','previous_partial_motion_reconciled':marker.get('status')=='reconciled_partial_motion'},
                'stage_token':hashlib.sha256(GENERAL.read_bytes()).hexdigest(),
                'stage_origin':'guarded_general_action_not_a_grasp_stage','snapshot_incompatible':incompatible,
                'receipt':marker,'release_pending':marker.get('release_pending',False)}
        except (OSError,ValueError,KeyError,TypeError):return unknown

    def current(self,snapshot=None):
        general=self.general(snapshot)
        if general is not None:return general
        unavailable={'phase':'global','evidence':{},'stage_token':None,
                     'stage_origin':'no_confirmed_current_observation_pose_execution'}
        try:
            if INTERRUPTED.exists():
                marker = bounded_json(INTERRUPTED)
                if marker.get('skill') == 'move_to_observation_pose':
                    retained = bounded_json(RETAINED)
                    if marker.get('driver_pid') == retained.get('driver_pid'):
                        return {**unavailable, 'phase':'unknown',
                                'stage_origin':'observation_pose_interrupted',
                                'requires_reference_reconciliation':True,
                                'interrupted_motion':marker}
            receipt=bounded_json(RECEIPT)
            reassessed=receipt.get('source')=='original_guarded_executor_arrival_reassessment'
            if receipt['skill'] not in ('move_to_observation_pose','approach','visual_align','grasp','lift','retreat_for_observation') or receipt['source'] not in ('original_guarded_executor','original_guarded_executor_arrival_reassessment'):
                raise ValueError('invalid_receipt')
            directory=(BASE/receipt['bundle_id']).resolve()
            if not directory.is_relative_to(BASE.resolve()):raise ValueError('invalid_bundle')
            result_path=directory/'execution/result.json'
            if reassessed:
                original=bounded_json(result_path)
                if (receipt['skill']!='approach' or original.get('success') is not False
                    or original.get('error')!='actual_goal_not_reached'
                    or hashlib.sha256(result_path.read_bytes()).hexdigest()!=receipt.get('original_result_sha256')):
                    raise ValueError('arrival_reassessment_original_mismatch')
                result_path=directory/'execution/arrival_reassessment.json'
            result=bounded_json(result_path);manifest=bounded_json(directory/'bundle.json')
            if reassessed:
                if result.get('authorization')=='same_execution_scoped_policy_no_motion_recheck':
                    policy_path=directory/'execution/arrival_policy.json';policy=bounded_json(policy_path)
                    policy_ok=(hashlib.sha256(policy_path.read_bytes()).hexdigest()==result.get('policy_sha256')
                        and policy.get('position_tolerance_mm') in (3.,5.)
                        and result.get('position_tolerance_mm')==policy.get('position_tolerance_mm')
                        and result.get('orientation_tolerance_deg')==policy.get('orientation_tolerance_deg')==1.
                        and result.get('motion_commands')==0)
                else:
                    policy_ok=(result.get('position_tolerance_mm')==5. and result.get('orientation_tolerance_deg')==1.
                        and result.get('authorization')=='user explicitly approved 5mm arrival tolerance and continue')
                if not policy_ok or result.get('original_result_sha256')!=receipt.get('original_result_sha256'):
                    raise ValueError('arrival_reassessment_policy_mismatch')
            continuation=receipt['skill'] in ('visual_align','grasp','lift')
            if continuation:
                confirmed=(result.get('status')=='succeeded' and
                    (result.get('evidence',{}).get('outcome',{}).get('state')=='contact_candidate'
                     if receipt['skill']=='grasp' else result.get('evidence',{}).get('arrival',{}).get('arrived') is True))
            else:
                confirmed=result.get('success') is True and result.get('arrival',{}).get('arrived') is True
            if (hashlib.sha256(result_path.read_bytes()).hexdigest()!=receipt['result_sha256']
                or not confirmed
                or manifest.get('skill')!=receipt['skill']
                or manifest.get('source')!='current_robot_planning' or manifest.get('replay') is not False
                or manifest['driver_pid']!=receipt['driver_pid']):raise ValueError('execution_not_confirmed')
            retained=bounded_json(RETAINED)
            if retained['driver_pid']!=receipt['driver_pid']:
                raise ValueError('driver_changed')
            if INTERRUPTED.exists():
                interrupted=bounded_json(INTERRUPTED)
                if (interrupted.get('driver_pid')==retained['driver_pid']
                    and interrupted.get('motion_last_wall_ns',0)>receipt['completed_unix_ns']):
                    result_file=(BASE/interrupted['bundle_id']/'execution/result.json').resolve()
                    if (not result_file.is_relative_to(BASE.resolve())
                        or hashlib.sha256(result_file.read_bytes()).hexdigest()!=interrupted['result_sha256']):
                        return {**unavailable,'phase':'unknown','stage_origin':'interrupted_motion_evidence_invalid'}
                    if RECONCILIATION.exists():
                        reconciled=bounded_json(RECONCILIATION)
                        if (reconciled.get('source')=='operator_approved_interrupted_reference_reconciliation'
                            and reconciled.get('driver_pid')==retained['driver_pid']
                            and reconciled.get('interrupted_bundle_id')==interrupted['bundle_id']
                            and reconciled.get('interrupted_marker_sha256')==hashlib.sha256(INTERRUPTED.read_bytes()).hexdigest()
                            and reconciled.get('retained_sha256')==hashlib.sha256(RETAINED.read_bytes()).hexdigest()):
                            library=bounded_json(ROOT/'generated/stage3_gripper_measured_start_v2_20261130/staging/manifest.json')['library']
                            if library not in (Path('/proc')/str(retained['driver_pid'])/'maps').read_text():raise ValueError('driver_not_current')
                            if snapshot is not None and any(f.get('components',{}).get('image',{}).get('received_unix_ns',0)<=reconciled['applied_unix_ns'] for f in snapshot['frames'].values()):
                                return {**unavailable,'phase':'unknown','snapshot_incompatible':True,'stage_origin':'observation_predates_reference_reconciliation'}
                            return {'phase':'interrupted','reference_reconciled':True,
                                'stage_origin':'interrupted_motion_with_operator_approved_measured_reference',
                                'stage_token':hashlib.sha256(RECONCILIATION.read_bytes()).hexdigest(),
                                'evidence':{'reference_reconciled':True,'actual_motion_interrupted':True},
                                'receipt':{'bundle_id':interrupted['bundle_id'],'skill':interrupted['skill'],
                                    'driver_pid':interrupted['driver_pid'],'source':'interrupted_execution_not_arrival','completed':False},
                                'last_successful_receipt':receipt,'interrupted_motion':interrupted,
                                'current_pose_independently_measured':False}
                    return {**unavailable,'phase':'unknown',
                        'stage_origin':'original_executor_motion_interrupted_after_last_success',
                        'requires_reference_reconciliation':True,'last_successful_receipt':receipt,
                        'interrupted_motion':interrupted}
            if hashlib.sha256(RETAINED.read_bytes()).hexdigest()!=receipt['retained_sha256']:
                return {**unavailable,'phase':'unknown',
                        'stage_origin':'same_driver_reference_changed_without_matching_execution_receipt'}
            library=bounded_json(ROOT/'generated/stage3_gripper_measured_start_v2_20261130/staging/manifest.json')['library']
            if library not in (Path('/proc')/str(receipt['driver_pid'])/'maps').read_text():
                raise ValueError('driver_not_current')
            if snapshot is not None:
                for frame in snapshot['frames'].values():
                    if (frame.get('source')!='robot_bridge'
                        or frame.get('components',{}).get('image',{}).get('received_unix_ns',0)<=receipt['completed_unix_ns']):
                        return {**unavailable,'snapshot_incompatible':True,
                                'stage_origin':'observation_predates_confirmed_execution'}
            phase={'retreat_for_observation':'local','move_to_observation_pose':'local','approach':'approached',
                   'visual_align':'aligned','grasp':'closed','lift':'lifted'}[receipt['skill']]
            return {'phase':phase,'evidence':{'observation_pose_arrived':receipt['skill']!='retreat_for_observation',
                                            'observation_recovery_arrived':receipt['skill']=='retreat_for_observation',
                                            'approach_arrived':phase in ('approached','aligned','closed','lifted'),
                                            'grasp_candidate':phase in ('closed','lifted')},
                    'stage_token':hashlib.sha256(RECEIPT.read_bytes()).hexdigest(),
                    'stage_origin':'confirmed_original_executor_and_unchanged_retained_reference',
                    'receipt':receipt,'current_pose_independently_measured':False}
        except (OSError,ValueError,KeyError,TypeError):
            return unavailable
