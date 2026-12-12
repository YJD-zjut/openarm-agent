import hashlib
import json
import time
from openarm_mcp.station_history import station_history


def put(path, value):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(json.dumps(value))


def test_receipts(tmp_path):
    adapter = tmp_path / "integrations/mcp"
    runtime = adapter / "runtime"
    source = tmp_path / "logs/measured_gripper_startup_example"
    ref = tmp_path / "generated/j4_terminal_test/last_cartesian_state.json"
    read = lambda: station_history(adapter)
    assert read()["reference"]["status"] == read()["protected_scene"]["status"] == "unknown"
    state = dict(driver_pid=42, wire_q=[0]*7, fresh_driver_startup=True, source=str(source))
    put(ref, state)
    put(source / "cartesian_startup_state.json", state)
    put(source / "startup_summary.json", dict(pid=42, wire_q=[0]*7, startup_pass=True))
    watch = source / "startup_hold/outcome.json"
    put(watch, dict(pid=42, static_watch_passed=True))
    config = tmp_path / "config/scene/measured_20261130.json"
    put(config, {})
    d = runtime / "protected_scene/first"
    put(d / "result.json", dict(directory=str(d), finished_ns=time.time_ns()-10**12,
        status="verified", maintenance_pending=False, apply_attempted=False,
        config_sha256=hashlib.sha256(config.read_bytes()).hexdigest()))
    data = read()
    assert not data["execution_authorized"]
    assert data["reference"]["status"] == "startup_records_match"
    assert data["protected_scene"]["age_seconds"] >= 1000
    put(watch, dict(pid=41, static_watch_passed=True))
    put(config, {"changed": True})
    assert read()["reference"]["status"] == "records_disagree"
    assert read()["protected_scene"]["status"] == "no_matching_readback"
    put(runtime / "attempts/scene_maintenance.json", {})
    ref.write_text("{")
    assert read()["protected_scene"]["status"] == "maintenance_pending"
    assert read()["reference"]["status"] == "unknown"
