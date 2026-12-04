"""Offline Qwen action prediction. This module has no motion interface."""
import base64
import json
import math
import re
import time
from dataclasses import asdict, dataclass
from urllib.request import ProxyHandler, Request, build_opener

from .config import ENDPOINT, MODEL
from .easg import _rigid

NUMBER = r"[+-][0-9]+\.[0-9]{2}"
VECTOR = ",".join([NUMBER] * 4)
ACTION = re.compile(rf"[01]\|{VECTOR}\|{VECTOR}\|{NUMBER}")
MAX_TRANSLATION_CM = 10
MAX_ROTATION_DEG = 180
MAX_AGE_NS = 5_000_000_000
MAX_SKEW_NS = 50_000_000
OPTIONS = {"num_ctx": 4096, "num_predict": 1024, "temperature": 0, "seed": 42}


@dataclass(frozen=True)
class Action:
    done: bool
    direction_tcp: tuple
    distance_cm: float
    rotation_axis_tcp: tuple
    angle_deg: float
    gripper_opening: float


def parse_action(raw):
    """Apply appendix B's grammar without stripping whitespace or repairing output."""
    if not isinstance(raw, str) or not ACTION.fullmatch(raw):
        raise ValueError("invalid_action_syntax")
    state, translation, rotation, gripper = raw.split("|")
    *direction, distance = map(float, translation.split(","))
    *axis, angle = map(float, rotation.split(","))
    return Action(state == "1", tuple(direction), distance, tuple(axis), angle, float(gripper))


def action_errors(action):
    errors = []
    if not 0 <= action.distance_cm <= MAX_TRANSLATION_CM:
        errors.append("distance_out_of_range")
    if not -MAX_ROTATION_DEG <= action.angle_deg <= MAX_ROTATION_DEG:
        errors.append("angle_out_of_range")
    if not 0 <= action.gripper_opening <= 1:
        errors.append("gripper_out_of_range")
    for vector, magnitude, label in (
        (action.direction_tcp, action.distance_cm, "direction"),
        (action.rotation_axis_tcp, action.angle_deg, "axis"),
    ):
        valid = all(-1 <= value <= 1 for value in vector)
        valid = valid and (math.isclose(math.hypot(*vector), 1, abs_tol=0.009)
                           if magnitude else vector == (0, 0, 0))
        if not valid:
            errors.append(f"invalid_{label}")
    if action.done and (action.distance_cm or action.angle_deg):
        errors.append("completion_with_motion")
    return errors


def finite(value):
    return type(value) in (int, float) and -math.inf < value < math.inf


def rigid_transform(value):
    try:
        return _rigid(value)
    except OverflowError:
        return False


def observation_errors(metadata, now_ns):
    image, joints, geometry = (section if isinstance(section, dict) else {}
                               for section in map(metadata.get, ("image", "joint_state", "grounding")))
    capture = image.get("received_unix_ns")
    stamp = joints.get("stamp_ns")
    errors = []
    if type(capture) is not int or capture <= 0 or not 0 <= now_ns - capture <= MAX_AGE_NS:
        errors.append("observation_missing_stale_or_future")
    if (type(capture) is not int or type(stamp) is not int or stamp <= 0
            or abs(stamp - capture) > MAX_SKEW_NS):
        errors.append("joint_rgb_not_synchronized")
    names, positions = joints.get("name", []), joints.get("position", [])
    if (not isinstance(names, list) or len(names) != 7
            or any(not isinstance(n, str) or not n for n in names) or len(set(names)) != 7
            or not isinstance(positions, list) or len(positions) != 7
            or not all(finite(v) for v in positions)):
        errors.append("invalid_joint_state")
    if geometry.get("extrinsic_review_status") != "verified":
        errors.append("extrinsics_unverified")
    if not all(rigid_transform(geometry.get(key)) for key in ("T_base_tcp", "T_camera_tcp")):
        errors.append("invalid_tcp_geometry")
    if (not image.get("camera_serial") or image.get("camera_serial") != geometry.get("camera_serial")
            or not geometry.get("tcp_frame")):
        errors.append("camera_or_tcp_frame_unverified")
    if geometry.get("usable_for_action") is not True:
        errors.append("gateway_geometry_unusable")
    return errors


PROMPT = """Predict one incremental TCP-local end-effector action for the task.
Output exactly one line with no spaces or explanation:
state|dx,dy,dz,distance_cm|rx,ry,rz,angle_deg|gripper
State 0 means ongoing, 1 means complete. Each other field has an explicit sign and two decimal places.
For nonzero motion, give the unit translation direction and unit rotation axis in the current TCP frame.
Use zero vectors with zero motion. Distance is 0 to 10 cm, angle is signed from -180 to 180 degrees
(right-hand rule), and gripper is 0 (closed) to 1 (open). A completed task has zero pose change.
If projected axes are visible, positive X is red, Y green and Z blue.
"""


@dataclass(frozen=True)
class EASGActionPolicy:
    model: str = MODEL
    timeout: float = 90
    raw_template: bool = False
    format_example: bool = False
    num_predict: int = OPTIONS["num_predict"]

    def predict(self, task, image, metadata, *, variant, think, history=None, robot_state=None,
                depth_cm=None, input_errors=()):
        if variant not in ("A", "B", "C"):
            raise ValueError("unknown experiment variant")
        errors = list(input_errors)
        geometry = metadata.get("grounding")
        geometry = geometry if isinstance(geometry, dict) else {}
        if not image:
            errors.append("image_unavailable")
        if variant in ("B", "C") and geometry.get("projection_valid") is not True:
            errors.append("projection_unavailable")
        if variant == "C" and (
            geometry.get("distance_valid") is not True
            or not finite(depth_cm) or not 0 < depth_cm <= 1000
        ):
            errors.append("metric_approach_distance_unavailable")
        prompt = PROMPT
        if self.format_example:
            prompt += ("\nSerialization example only. Infer values from the actual task:\n"
                       "0|-0.60,+0.80,+0.00,+1.25|+1.00,+0.00,+0.00,-12.00|+0.75\n")
        prompt += "\nTask: " + task
        if depth_cm is not None and variant == "C":
            prompt += f"\nMeasured TCP +Z distance to surface: {depth_cm:.2f} cm."
        if robot_state is not None:
            prompt += "\nCurrent robot state: " + json.dumps(robot_state, ensure_ascii=False)
        if history is not None:
            prompt += "\nRecorded prior observations: " + json.dumps(history, ensure_ascii=False)

        def check_observation():
            return observation_errors(metadata, time.time_ns()) + errors

        result = {
            "raw_action": None, "predicted_action": None, "validated_action": None,
            "executed_action": None, "syntax_valid": None, "action_errors": None,
            "observation_errors": check_observation(), "input_errors": errors,
            "prompt": prompt, "latency_ms": None, "request_elapsed_ms": None,
            "status": "input_unavailable",
        }
        # A record can be used to study model output even if it fails the acceptance gate.
        # Missing experimental modalities and invalid image data prevent inference.
        if errors:
            return result
        payload = {
            "model": self.model, "stream": False, "think": think,
            "options": {**OPTIONS, "num_predict": self.num_predict},
            "messages": [{"role": "user", "content": prompt,
                          "images": [base64.b64encode(image).decode("ascii")]}],
        }
        start = time.monotonic()
        try:
            response = self._generate(payload) if self.raw_template else self._chat(payload)
            raw = response["message"]["content"]
        except (OSError, KeyError, ValueError, TypeError) as exc:
            result.update(status="inference_failed", inference_error=str(exc),
                          request_elapsed_ms=round((time.monotonic() - start) * 1000, 2))
            return result
        elapsed = round((time.monotonic() - start) * 1000, 2)
        result.update(raw_action=raw, latency_ms=elapsed, request_elapsed_ms=elapsed,
                      observation_errors=check_observation(), status="rejected",
                      ollama={key: response.get(key) for key in (
                          "model", "done", "done_reason", "total_duration", "load_duration",
                          "prompt_eval_duration", "eval_duration", "eval_count")},
                      thinking_emitted=bool(response["message"].get("thinking")),
                      thinking_state=response["message"].get(
                          "thinking_state", "present" if response["message"].get("thinking") else "absent"))
        try:
            prediction = parse_action(raw)
        except ValueError:
            result["syntax_valid"] = False
            return result
        predicted = asdict(prediction)
        semantic_errors = action_errors(prediction)
        if response.get("done") is not True or response.get("done_reason") != "stop":
            semantic_errors.append("generation_incomplete")
        result.update(syntax_valid=True, predicted_action=predicted, action_errors=semantic_errors)
        if not semantic_errors and not result["observation_errors"]:
            result.update(status="validated", validated_action=predicted)
        return result

    def _generate(self, payload):
        message = payload["messages"][0]
        content = message["content"].replace("<|", "〈|").replace("|>", "|〉")
        think = payload["think"]
        prompt = ("<|im_start|>user\n[img-0]\n" + content
                  + "<|im_end|>\n<|im_start|>assistant\n<think>\n")
        if not think:
            prompt += "\n</think>\n\n"
        request = {key: payload[key] for key in ("model", "stream", "options")}
        request.update(raw=True, prompt=prompt, images=message["images"])
        response = self._request("/api/generate", request)
        raw = response["response"]
        thinking = bool(response.get("thinking"))
        state = "present" if thinking else "absent"
        if "</think>" in raw:
            trace, _, raw = raw.partition("</think>")
            thinking = thinking or bool(trace.strip())
            state = "present" if thinking else "empty"
            raw = raw.removeprefix("\n\n")
        elif "<think>" in raw or (think and not thinking):
            # The opening tag is prefilled. Without a closing tag or a separate
            # thinking field we cannot distinguish output from unfinished thinking.
            raw = None
            state = "unconfirmed"
        return {**response, "message": {"content": raw, "thinking": thinking,
                                        "thinking_state": state}}

    def _chat(self, payload):
        return self._request("/api/chat", payload)

    def _request(self, route, payload):
        request = Request(ENDPOINT + route, json.dumps(payload).encode(),
                          {"Content-Type": "application/json"})
        with build_opener(ProxyHandler({})).open(request, timeout=self.timeout) as response:
            return json.load(response)
