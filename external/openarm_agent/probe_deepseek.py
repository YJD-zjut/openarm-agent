"""Bounded DeepSeek validation with archived images and local Mock execution."""
from datetime import datetime, timezone
import json
import math
from pathlib import Path

from openarm_agent.agent import run
from openarm_agent.bridge import RobotSnapshot
from openarm_agent.vlm import DeepSeekBackend

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "results/EASG-E08"
SCENES = ("offset_right", "near_hold_1", "occluded_1", "absent")


def main():
    backend = DeepSeekBackend()
    out = ROOT / "results" / datetime.now(timezone.utc).strftime("deepseek_agent_%Y%m%d_%H%M%S_%f")
    out.mkdir()

    def record(name, prompt, images=(), max_tokens=192):
        answer = error = None
        try:
            answer, _ = backend.complete(prompt, images=images, max_tokens=max_tokens)
        except (ValueError, OSError) as exc:
            error = str(exc)
        (out / f"{name}.json").write_text(json.dumps(dict(answer=answer, error=error,
            call=backend.last_call), ensure_ascii=False, indent=2) + "\n")
        print(name, "pass" if error is None else error, flush=True)
        return answer

    if record("text", 'Return a JSON object with the string field status set to ready.', max_tokens=32) != {"status": "ready"}:
        return 1
    truth = json.loads((DATA / "manifest.json").read_text())["scenes"]
    scores = {}
    for scene in SCENES:
        prediction = record(scene, (
            "Inspect this original 640x480 wrist-camera image. Return JSON with "
            "target_visible (boolean), top_face_localizable (boolean), "
            "center_u and center_v (top-face center in original pixels, u 0..639, "
            "v 0..479, or both null when absent or ambiguous), and "
            "relative_to_gripper (brief image-space description, or null when absent). "
            "Do not guess an occluded top-face center. Do not infer physical clearance."
        ), [(DATA / truth[scene]["file"]).read_bytes()])

        label = truth[scene]
        if not isinstance(prediction, dict):
            scores[scene] = {"valid": False}
            continue
        u, v = prediction.get("center_u"), prediction.get("center_v")
        valid_center = all(type(x) in (int, float) and math.isfinite(x) and 0 <= x <= limit
                           for x, limit in ((u, 639), (v, 479)))
        expected = label["center_px"]
        scores[scene] = {
            "visibility_correct": prediction.get("target_visible") is label["target_visible"],
            "localizability_correct": prediction.get("top_face_localizable") is label["top_face_localizable"],
            "center_in_range": valid_center,
            "center_error_px": math.dist((u, v), expected) if valid_center and expected else None,
            "correct_rejection": (prediction.get("top_face_localizable") is False and
                                  u is None and v is None) if expected is None else None,
        }

    (out / "visual_scores.json").write_text(json.dumps(scores, indent=2) + "\n")

    class Replay:
        def observe(self, *, timeout):
            return RobotSnapshot("e08:offset_right", datetime.fromtimestamp(
                truth["offset_right"]["host_received_unix_ns"] / 1e9, timezone.utc),
                {"joint_state": {"available": False, "source": "archived RGB only"}},
                {"d435": (DATA / truth["offset_right"]["file"]).read_bytes()}, [])

    trace = run("观察红色方块并报告是否具备抓取信息", decision=backend, log_dir=out,
                bridge=Replay(), real_observation=True, camera="d435", observation_fixture=True)
    print(trace["final_result"], out, flush=True)
    return int(trace["final_result"] != "read_only_drill_complete")


if __name__ == "__main__":
    raise SystemExit(main())
