"""Opt-in task session; importing never connects to hardware.

Uses existing run_chain for reviewed TRANSPORT/PLACE pose execution. Release is
an injected reviewed gripper operation, never an assumed mirror of closure.
All new task policy remains an offline candidate until operator approval.
"""
import json
from pathlib import Path
from execution.moveit_pose6d import run_chain


def task_choices(phase, outcome=None):
    observe = ('observe_global', 'observe_local', 'stop')
    next_step = {'OBSERVE': 'prepare_grasp', 'PREPARE_GRASP': 'grasp',
                 'GRASP': 'verify_grasp', 'VERIFY_GRASP': 'transport',
                 'TRANSPORT': 'prepare_place', 'PREPARE_PLACE': 'place',
                 'PLACE': 'verify_place', 'VERIFY_PLACE': 'stop'}
    if outcome != 'confirmed': return observe
    return (next_step[phase], *observe)


def verify_place(evidence):
    """Consume multimodal evaluator verdicts, not gripper-open command success.

Pixel/depth evaluation is injected; no new numeric success thresholds here.
"""
    required = ('object_left_gripper', 'object_in_target_region', 'object_supported')
    if not evidence.get('revision') or not evidence.get('rgbd_evidence'):
        return {'result': 'uncertain', 'next_skill': 'observe_global'}
    if any(evidence.get(k) is False for k in required):
        return {'result': 'failed', 'next_skill': 'observe_global'}
    confirmed = all(evidence.get(k) is True for k in required)
    return {'result': 'confirmed' if confirmed else 'uncertain',
            'next_skill': 'stop' if confirmed else 'observe_global',
            'revision': evidence['revision'], 'position_error_m': evidence.get('position_error_m')}


class PickPlaceSession:
    def __init__(self, directory, scene_manager):
        self.directory = Path(directory); self.directory.mkdir(parents=True, exist_ok=True)
        self.scene = scene_manager

    def record(self, skill, result):
        with (self.directory/'history.jsonl').open('a') as f:
            f.write(json.dumps({'skill': skill, 'result': result})+'\n')
        return result

    def execute_pose(self, skill, hooks, goal, request_id, *, user_authorized=False):
        if skill not in ('transport', 'place'):
            raise ValueError('unsupported_pose_skill')
        if not user_authorized:
            return self.record(skill, {'success': False, 'reason': 'hardware_not_authorized',
                                       'motion_commands': 0})
        result = run_chain(hooks, goal, self.directory/request_id, request_id)
        return self.record(skill, result)

    def release(self, oid, reviewed_open_operation, *, user_authorized=False):
        if not user_authorized:
            return self.record('release', {'success': False, 'reason': 'hardware_not_authorized', 'motion_commands': 0})
        # Mark uncertainty BEFORE sending, since a timeout can still mean release.
        self.scene.release_candidate(oid)
        result = reviewed_open_operation()
        return self.record('release', {'execution': result, 'placement_confirmed': False,
                                       'next_skill': 'verify_place'})

    def finish_place(self, oid, observed_object, evidence):
        verdict = verify_place(evidence)
        if verdict['result'] == 'confirmed':
            self.scene.confirm_release(oid, observed_object,
                evidence_revision=evidence['revision'], released=True, in_region=True)
        return self.record('verify_place', verdict)
