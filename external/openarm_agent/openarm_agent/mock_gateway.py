"""In-process implementation of the RobotBridge contract for simulation."""
from copy import deepcopy
from dataclasses import asdict, replace
from datetime import datetime, timezone
from threading import Lock
from time import monotonic

from .bridge import RobotSnapshot, SkillStatus
from .perception import Scene
from .skills import MockExecutor
from .schemas import Skill
from .skill_graph import validate_approach, validate_refreshed_approach


class MockGateway:
    def select_camera(self, camera):
        """Mock observation routing only, not a simulated arm movement."""
        if camera not in ('d415','d435'):
            raise ValueError('unknown_observation_camera')
        self.visual_phase = 'global' if camera == 'd415' else 'local'

    def __init__(self, *, fail_grasp_once=False, lose_reply_once=False, approach_observation=None, visual_observe=None, visual_target=None):
        self.executor = MockExecutor(Scene(), fail_grasp_once)
        self.lose_reply_once = lose_reply_once
        self._approach_observation = approach_observation
        self._revision = 0
        self._requests = {}
        self._lock = Lock()
        self._visual_source = visual_observe
        self._visual_target = visual_target
        self._visual_snapshot = None
        self.visual_phase = "global"
        self.visual_actions = []

    @property
    def easg_enabled(self):
        return self._approach_observation is not None

    @staticmethod
    def _now():
        return datetime.now(timezone.utc)

    def observe(self, *, timeout):
        with self._lock:
            if self._visual_source is not None:
                frame = self._visual_source(self.visual_phase, timeout)
                self._visual_snapshot = replace(frame, revision=f"{self._revision}:{frame.revision}")
                if frame.depth_images:
                    state = deepcopy(self._visual_snapshot.robot_state)
                    state['rgbd'][frame.camera_id]['snapshot_revision'] = self._visual_snapshot.revision
                    self._visual_snapshot = replace(self._visual_snapshot, robot_state=state)
                return deepcopy(self._visual_snapshot)
            return RobotSnapshot(str(self._revision), self._now(),
                                 asdict(self.executor.scene), {}, [])

    def preview_refreshed_approach(self, target_id, delta, *, refresh, timeout):
        """Refresh a proposal's evidence before allowing an in-process preview."""
        original = self._approach_observation
        if original is None:
            raise ValueError("Approach preview requires the proposal's original observation")
        started = monotonic()
        refreshed = None
        errors = ["observation_refresh_missing"]
        try:
            refreshed = refresh(timeout=timeout)
        except (OSError, ValueError, KeyError, TypeError) as error:
            errors = [f"observation_refresh_failed:{type(error).__name__}"]
        elapsed_ms = round((monotonic() - started) * 1000, 3)
        with self._lock:
            now = self._now()
            target = None
            if refreshed is not None:
                target, errors = validate_refreshed_approach(
                    original, refreshed, target_id, delta, now)
            if target is not None:
                if target_id in self.executor.scene.objects:
                    self.executor.approach_targets.append(target)
                else:
                    errors = ["unknown_mock_target"]
                    target = None
        return {
            "proposal_frame": self._frame_audit(original, now),
            "refreshed_frame": self._frame_audit(refreshed, now),
            "refresh_ms": elapsed_ms,
            "accepted": target is not None,
            "reasons": errors or ["refreshed_target_pose_and_clearance_confirmed"],
            "next_skill": Skill.OBSERVE.value if target is None else None,
            "mock_previews": int(target is not None),
        }

    @staticmethod
    def _frame_audit(frame, now):
        if frame is None:
            return None
        stamp = frame.captured_at
        return {
            "revision": frame.revision,
            "captured_at": stamp.isoformat() if stamp else None,
            "age_ms": round((now - stamp).total_seconds() * 1000, 3)
            if stamp and stamp.utcoffset() is not None else None,
        }

    def submit(self, request, *, timeout):
        with self._lock:
            saved = self._requests.get(request.request_id)
            if saved is not None:
                original, status = saved
                if original == request:
                    return status
                return self._status(request.request_id, "rejected", False, "request_id_conflict")

            if self._visual_source is not None:
                status = self._submit_visual(request)
            elif request.expected_revision != str(self._revision):
                status = self._status(request.request_id, "rejected", False, "stale_revision")
            elif request.target_id != request.parameters.get("object_id") or request.constraints:
                status = self._status(request.request_id, "rejected", False, "invalid_request")
            else:
                try:
                    if request.skill == Skill.APPROACH and (
                        self.easg_enabled or "delta_tcp_m" in request.parameters
                    ):
                        if not self.easg_enabled:
                            raise ApproachRejected(["approach_observation_missing"])
                        target, errors = validate_approach(
                            self._approach_observation, request.expected_revision,
                            request.parameters.get("delta_tcp_m"), self._now(),
                        )
                        if errors:
                            raise ApproachRejected(errors)
                        result = self.executor.execute_approach(request.target_id, target)
                    else:
                        result = self.executor.execute(request.skill, request.parameters)
                except ApproachRejected as error:
                    status = self._status(request.request_id, "rejected", False, str(error))
                except ValueError:
                    status = self._status(request.request_id, "rejected", False, "invalid_skill_call")
                else:
                    self._revision += 1
                    status = self._status(request.request_id, "completed",
                                          result["ok"], result.get("error"))

            self._requests[request.request_id] = (deepcopy(request), status)
            if status.status == "completed" and self.lose_reply_once:
                self.lose_reply_once = False
                raise TimeoutError("Simulated response loss after execution")
            return status

    def _submit_visual(self, request):
        from .skill_graph import validate_visual_request
        from .visual_task import require_fresh

        try:
            if self._visual_snapshot is None:
                raise ValueError("visual_observation_missing")
            require_fresh(self._visual_snapshot, self._now())
            validate_visual_request(request, self._visual_snapshot, self.visual_phase, self._visual_target)
        except ValueError as error:
            return self._status(request.request_id, "rejected", False, str(error))
        if request.skill is Skill.MOVE_TO_OBSERVATION_POSE:
            self.visual_phase = "local"
        self.visual_actions.append(deepcopy(request))
        self._visual_snapshot = None
        self._revision += 1
        return self._status(request.request_id, "completed", True, None)

    def status(self, request_id, *, timeout):
        with self._lock:
            entry = self._requests.get(request_id)
            if entry is None:
                return self._status(request_id, "unknown", None, "request_not_found")
            return entry[1]

    def _status(self, request_id, status, success, error):
        return SkillStatus(request_id, status, str(self._revision), self._now(), success, error)


class ApproachRejected(ValueError):
    def __init__(self, errors):
        super().__init__(", ".join(errors))
