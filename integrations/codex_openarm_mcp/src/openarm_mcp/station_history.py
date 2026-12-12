"""Read-only historical receipts. No ROS calls, admission checks or writes."""
import hashlib
import json
from pathlib import Path
import time

ADAPTER = Path(__file__).resolve().parents[2]


def _read(path):
    value = json.loads(path.read_bytes())
    if not isinstance(value, dict):
        raise ValueError("expected object")
    return value


def _binding(root):
    state = _read(root / "generated/j4_terminal_test/last_cartesian_state.json")
    source = Path(state["source"])
    if (source.parent != root / "logs" or not source.name.startswith("measured_gripper_startup_")
            or source.is_symlink() or state.get("fresh_driver_startup") is not True):
        return {"status": "no_startup_binding_in_current_record"}
    summary = _read(source / "startup_summary.json")
    watch = _read(source / "startup_hold/outcome.json")
    pid = state["driver_pid"]
    wire = state["wire_q"]
    if not (type(pid) is int and pid > 0 and isinstance(wire, list) and len(wire) == 7
            and summary["pid"] == watch["pid"] == pid and summary["wire_q"] == wire
            and summary["startup_pass"] is True and watch["static_watch_passed"] is True
            and state == _read(source / "cartesian_startup_state.json")):
        return {"status": "records_disagree"}
    return {"status": "startup_records_match", "recorded_pid": pid, "receipt": source.name}


def _scene(root, runtime):
    if (runtime / "attempts/scene_maintenance.json").exists():
        return {"status": "maintenance_pending"}
    directory = max((runtime / "protected_scene").iterdir(), key=lambda p: p.stat().st_mtime_ns)
    data = _read(directory / "result.json")
    age = time.time_ns() - data["finished_ns"]
    digest = hashlib.sha256((root / "config/scene/measured_20261130.json").read_bytes()).hexdigest()
    if (age < 0 or data["config_sha256"] != digest or data["directory"] != str(directory)
            or data["maintenance_pending"] is not False or data["status"] != "verified"
            or data["apply_attempted"] is not False):
        return {"status": "no_matching_readback"}
    return {"status": "historical_verified_readback", "receipt": directory.name,
            "age_seconds": round(age / 1e9, 2), "finished_ns": data["finished_ns"]}


def station_history(adapter=ADAPTER):
    root = adapter.parents[1]
    result = {"scope": "Historical files only. Current driver, hold, scene and physical clearance unknown. "
                       "Guarded runtime must revalidate. No motion permission.",
              "execution_authorized": False}
    for key, read in (("reference", lambda: _binding(root)),
                      ("protected_scene", lambda: _scene(root, adapter / "runtime"))):
        try:
            result[key] = read()
        except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError):
            result[key] = {"status": "unknown"}
    return result
