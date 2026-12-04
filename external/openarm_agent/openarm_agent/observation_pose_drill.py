"""Exercise the observation-pose transitions with a local mock and replay."""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from .agent import run
from .skill_graph import observation_pose_step

POSE_ID = "right_topdown_20261123_leg2"
ARCHIVE = f"openarm_skill_graph_demo/logs/{POSE_ID}/d435.png"


class MockObservationPoseExecutor:
    def __init__(self, replay, scenario):
        self.replay = replay
        self.scenario = scenario
        self.verified = False
        self.arrived = False

    def execute(self, request):
        expected = observation_pose_step(localization_verified=self.verified,
                                         observation_pose_arrived=self.arrived)
        if request["skill"] != expected:
            raise ValueError("Observation-pose precondition failed")
        if expected != "verify_localization" and request["parameters"] != {"pose_id": POSE_ID}:
            raise ValueError("Unknown observation pose ID")
        if expected == "verify_localization":
            self.verified = self.scenario != "unverified"
            return {"simulated": True, "ok": self.verified, "verified": self.verified,
                    "status": "verified_fixture" if self.verified else "verification_pending"}
        if expected == "enter_observation_pose":
            self.arrived = self.scenario != "pose_failure"
            return {"simulated": True, "ok": self.arrived, "arrived": self.arrived,
                    "status": "arrived" if self.arrived else "injected_pose_failure"}
        image = self.replay.read_bytes()
        if not image.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("Expected historical PNG replay")
        return {"simulated": True, "ok": True, "camera": "d435",
                "camera_source": "historical_replay", "archive": ARCHIVE,
                "artifact": str(self.replay), "bytes": len(image)}


def exercise(initial, replay, scenario, *, camera_source="live_d415"):
    if initial["final_result"] != "read_only_drill_complete":
        raise ValueError(f"Initial D415 observation failed: {initial.get('error')}")
    candidates = initial["localization"]["candidates"]
    if (initial["final_result"] != "read_only_drill_complete"
            or not candidates or any(candidate["usable_for_motion"] is not False
                                     for candidate in candidates)
            or initial["skill_calls"][0]["constraints"]["purpose"] != "verify_localization"):
        raise ValueError("Expected a live unverified candidate and a verification request")
    executor = MockObservationPoseExecutor(replay, scenario)
    steps = [{
        "camera_source": camera_source,
        "request": ({"method": "GET", "path": "/observation/global", "timeout": 5.0}
                    if camera_source == "live_d415" else
                    {"method": "replay", "source_run_id": initial["run_id"]}),
        "result": initial["observations"][0],
        "elapsed_ms": initial["observe_ms"],
    }]
    revision = initial["observations"][0]["revision"]
    for _ in range(3):
        skill = observation_pose_step(localization_verified=executor.verified,
                                      observation_pose_arrived=executor.arrived)
        if skill == "verify_localization":
            request = initial["skill_calls"][0]
            # The existing Agent expresses a verification request as read-only observe.
            mock_request = {**request, "skill": skill}
        else:
            request = {
                "request_id": uuid4().hex, "skill": skill, "target_id": "red_block",
                "parameters": {"pose_id": POSE_ID}, "expected_revision": revision,
                "constraints": {"simulation_only": True},
            }
            mock_request = request
        result = executor.execute(mock_request)
        steps.append({"request": request, "result": result,
                      "camera_source": "historical_d435_replay" if skill == "observe_local"
                      else camera_source if skill == "verify_localization" else None})
        if not result["ok"] or skill == "observe_local":
            break
    return {"scenario": scenario, "steps": steps, "d435_replayed": steps[-1]["result"].get(
        "camera_source") == "historical_replay"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--replay", required=True, type=Path)
    parser.add_argument("--candidate-replay", type=Path)
    parser.add_argument("--initial-run", type=Path,
                        help="Use an already captured D415 Agent run from this session")
    args = parser.parse_args()
    initial = (json.loads(args.initial_run.read_text()) if args.initial_run else
               run("根据 D415 判断红色方块定位候选是否需要核验。",
                   real_observation=True, camera="d415"))
    path = Path("logs") / f"{initial['run_id']}-observation-pose.json"
    report = {"created_at": datetime.now(timezone.utc).isoformat(),
              "initial_agent_run_id": initial["run_id"], "vlm_ms": initial["inference_latency"],
              "pose_id": POSE_ID, "scenarios": [],
              "initial_run_loaded_from_log": args.initial_run is not None}
    source = "recorded_live_d415" if args.initial_run else "live_d415"
    candidate_run = initial
    if (initial["final_result"] == "read_only_drill_complete"
            and not initial["localization"]["candidates"] and args.candidate_replay):
        report["live_d415_outcome"] = {
            "status": "no_candidate", "observe_ms": initial["observe_ms"],
            "request": initial["skill_calls"][0], "result": initial["skill_results"][0],
        }
        candidate_run = json.loads(args.candidate_replay.read_text())
        source = "historical_d415_agent_run_replay"
        report["candidate_replay_run_id"] = candidate_run["run_id"]
    for scenario in ("unverified", "pose_success", "pose_failure"):
        report["scenarios"].append(exercise(candidate_run, args.replay, scenario,
                                            camera_source=source))
    expected = [False, True, False]
    if [item["d435_replayed"] for item in report["scenarios"]] != expected:
        raise RuntimeError("Unexpected observation replay gate")
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(path)
    for scenario in report["scenarios"]:
        print(scenario["scenario"], [step["request"].get("skill", "GET")
                                    for step in scenario["steps"]])


if __name__ == "__main__":
    main()
