import ast
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from openarm_mcp.contracts import TOOL_NAMES
from openarm_mcp.server import dispatch_tool

PACKAGE = Path(__file__).resolve().parents[1] / "src" / "openarm_mcp"


@pytest.mark.parametrize("name", [
    "grasp", "move_arm", "open_gripper", "close_gripper", "execute_trajectory",
    "ros_action", "ros_service", "submit", "execute_skill", "register_tool",
    "shell", "python", "http_request", "get_robot_state", "get_camera_image",
])
def test_only_self_inspection_tools_can_be_dispatched(name):
    r = dispatch_tool(name, {})
    assert r.is_error
    assert r.structured_content["error"]["code"] == "read_only_boundary"


@pytest.mark.parametrize("arguments", [{"command": "SECRET_SENTINEL"}, [], "code", 0, False])
def test_tool_arguments_cannot_smuggle_operations(arguments):
    r = dispatch_tool("get_adapter_status", arguments)
    assert r.is_error
    assert r.structured_content["error"]["code"] == "invalid_arguments"
    assert "SECRET_SENTINEL" not in r.model_dump_json()


def test_capability_results_are_not_mutable_registrations():
    first = dispatch_tool("get_adapter_capabilities", {}).structured_content
    first["tools"].append("grasp")
    second = dispatch_tool("get_adapter_capabilities", {}).structured_content
    assert tuple(second["tools"]) == TOOL_NAMES
    assert not second["robot_bridge_connected"]


def test_app_source_has_no_execution_or_transport_imports():
    # Closed import allowlist: adding an integration requires explicit review.
    allowed = {"argparse", "contextlib", "contextvars", "functools", "json", "logging", "pathlib", "sys", "dataclasses",
               "tomllib", "tomli", "anyio", "mcp"}
    scoped = {
        "scene_engine.py": {"collections","copy","hashlib","threading","time","numpy"},
        "scene_geometry.py": {"cv2","numpy","planning","hashlib"},
        "scene_grasp.py": {"cv2","numpy","planning"},
        "action_effect.py": {"numpy","scipy"},
        "segment.py": {"base64","subprocess","time","cv2","numpy"},
        "lift_verification.py": {"cv2","numpy","baseline_rgbd_math"},
        "run_context.py": {"copy","time","uuid","jsonschema"},
            "server.py": {"time","hashlib","jsonschema"},
            "continuation_review.py": {"math"},
            "attempt_result.py": {"copy"},
            "attempt_jobs.py": {"fcntl","asyncio","math","uuid","os","re"},
            "continuous_attempt.py": {"time"},
        "task_evidence.py": {"hashlib","zlib","threading","re"},
        "decision_evidence.py": {"copy","hashlib","re","struct","cv2","numpy","scipy"},
        "skill_execution.py": {"re","subprocess","threading"},
        "robot_actions.py": {"subprocess","uuid","jsonschema"},
        "skill_preparation.py": {"re","subprocess","jsonschema","copy"},
        "state_evidence.py": {"math"},
        "stage_evidence.py": {"hashlib"},
        "grasp_preview.py": {"copy","hashlib","http","uuid","cv2","numpy","yaml","planning","controllers","time", "support_pose", "perception"},
        "bridge_reader.py": {"http", "socket", "time"},
        "observation_decode.py": {"base64", "copy", "io", "math", "re", "PIL", "openarm_agent"},
        "snapshot_store.py": {"collections", "copy", "re", "threading", "time", "uuid"},
        "observation_tools.py": {"base64", "copy", "re"},
        "skill_reader.py": {"openarm_agent", "copy", "math", "re"},
        "replay_reader.py": {"base64", "copy", "zlib", "numpy", "hashlib"},
    }
    forbidden_calls = {"eval", "exec", "compile", "__import__", "breakpoint"}
    forbidden_attributes = {"submit", "execute", "system", "popen", "Popen",
                            "create_client", "create_publisher", "ActionClient", "SkillExecutor"}
    for path in PACKAGE.rglob("*.py"):
        tree = ast.parse(path.read_text())
        permitted = allowed | scoped.get(path.name, set())
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                assert all(x.name.split(".")[0] in permitted for x in node.names), path
            if isinstance(node, ast.ImportFrom) and node.level == 0:
                # Import only reviewed pure functions/constants. No SceneManager or backend.
                if node.module.split(".")[0] == "scene":
                    assert (path.name,node.module,tuple(n.name for n in node.names)) in {
                        ("scene_grasp.py","scene.target_box",("box_from_top",)),
                        ("grasp_preview.py","scene.target_box",("LEGACY_SIDE_M",)),
                        ("action_effect.py","scene.manager",("transform",))}
                    continue
                assert node.module.split(".")[0] in permitted, path
                if node.module.startswith("controllers"):
                    assert node.module == "controllers.serial_chain_kinematics"
                    assert [n.name for n in node.names] == ["SerialChainKinematics"]
                if node.module.startswith("planning"):
                    assert node.module in {"planning.object_grasp", "planning.grasp_frames"}
                if node.module.startswith("openarm_agent"):
                    assert (node.module, tuple(n.name for n in node.names)) in {
                        ("openarm_agent.observation_client", ("ObservationClient",)),
                        ("openarm_agent.action_evidence", ("proposals", "grasp_admission")),
                        ("openarm_agent.schemas", ("Skill",))}
            if isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name):
                    assert node.func.id not in forbidden_calls, path
                if isinstance(node.func, ast.Attribute):
                    assert node.func.attr not in forbidden_attributes, path


def test_process_guard_rejects_io_and_project_action_imports():
    # This is a TEST subprocess, not a facility offered by the adapter.
    probe = '''
import json, sys, subprocess, socket
from openarm_mcp.contracts import install_readonly_boundary, FORBIDDEN_IMPORT_ROOTS
from openarm_mcp.errors import BoundaryViolation
from openarm_mcp.server import dispatch_tool
install_readonly_boundary()
denied = []
def attempt(label, operation):
    try:
        operation()
    except BoundaryViolation:
        denied.append(label)
    else:
        raise AssertionError("Boundary allowed forbidden operation")
attempt("process", lambda: subprocess.run([sys.executable, "-c", "pass"]))
attempt("network_socket", lambda: socket.socket(socket.AF_INET, socket.SOCK_STREAM))
attempt("can_socket", lambda: socket.socket(socket.AF_CAN, socket.SOCK_RAW, socket.CAN_RAW))
attempt("dns", lambda: socket.getaddrinfo("localhost", 80))
for root in FORBIDDEN_IMPORT_ROOTS:
    attempt("import:" + root, lambda root=root: __import__(root))
for name in ("get_adapter_status", "get_adapter_capabilities"):
    assert not dispatch_tool(name, {}).is_error
assert not any(root in sys.modules for root in FORBIDDEN_IMPORT_ROOTS)
print(json.dumps({"denied": sorted(denied)}))
'''
    env = {"PATH": os.defpath, "PYTHONPATH": str(PACKAGE.parent)}
    r = subprocess.run([sys.executable, "-I", "-c", probe], capture_output=True, text=True,
                       timeout=15, env=env)
    assert r.returncode == 0, r.stderr
    assert {"process", "network_socket", "can_socket", "dns"} <= set(json.loads(r.stdout)["denied"])
