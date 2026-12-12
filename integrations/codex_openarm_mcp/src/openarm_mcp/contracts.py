"""Closed tool surface and process-level restrictions for the stdio server.

The audit guard applies to this server process, not its parent Codex or tests.
It is defense in depth for a fixed, non-extensible tool dispatcher, not an OS
sandbox for arbitrary hostile Python code. No such execution facility exists.
"""
import sys
from contextlib import contextmanager
from contextvars import ContextVar

from .errors import BoundaryViolation

TOOL_NAMES = ("get_adapter_status", "get_adapter_capabilities")
OBSERVATION_TOOL_NAMES = ("get_camera_image", "get_camera_depth", "get_camera_intrinsics",
                          "get_robot_state", "get_robot_snapshot")
DENIED_CAPABILITIES = (
    "robot_motion", "gripper_control", "trajectory_execution", "ros_action",
    "ros_service", "controller_changes", "robot_bridge_submit", "skill_execution",
    "shell_execution", "python_execution", "http_requests", "network_access",
    "dynamic_tool_registration",
)
FORBIDDEN_IMPORT_ROOTS = frozenset({
    "rclpy", "rospy", "moveit", "moveit_msgs", "control_msgs", "can",
    "openarm_agent", "task_runtime", "controllers", "executors", "execution",
    "robot", "src",
})
_planning_read = ContextVar("openarm_isolated_plan", default=False)
_installed = False
_bridge_read = ContextVar("openarm_bridge_read", default=False)
_execution_process = ContextVar('openarm_execution_process', default=None)


@contextmanager
def execution_process_scope(argv):
    # Internal capability: not exposed as tool input or a generic process API.
    from pathlib import Path
    runner = Path(__file__).resolve().parents[4]/'integrations/codex_openarm_mcp/execution_worker/runner.py'
    if (len(argv) not in (6,7) or argv[:3] != ('/usr/bin/python3', str(runner), '--skill')
            or argv[3] not in ('approach','move_to_observation_pose','visual_align','grasp','lift','retreat_for_observation','robot_action')
            or argv[4] != '--bundle-id' or (len(argv)==7 and argv[6] not in ('--execute','--prepare'))):
        raise BoundaryViolation()
    token = _execution_process.set(argv)
    try:
        yield
    finally:
        _execution_process.reset(token)


@contextmanager
def bridge_read_scope():
    """Private reader capability, never a tool or a configurable network policy."""
    token = _bridge_read.set(True)
    try:
        yield
    finally:
        _bridge_read.reset(token)


@contextmanager
def isolated_plan_scope():
    """Only a fixed private planner; no user URL, ROS or controller transport."""
    token = _planning_read.set(True)
    try:
        yield
    finally:
        _planning_read.reset(token)


_segmenting = ContextVar("fixed_image_worker", default=False)


def _segment_argv():
    from pathlib import Path
    worker = Path(__file__).resolve().parents[2]/"perception_worker/clipseg.py"
    return (str(Path.home()/"rua-perception/env/bin/python"), "-I", "-B", str(worker))


@contextmanager
def segmentation_process():
    token = _segmenting.set(True)
    try:
        yield _segment_argv()
    finally:
        _segmenting.reset(token)


def _audit(event, args):
    if event == "subprocess.Popen" and _segmenting.get():
        expected = _segment_argv()
        if args[0] == expected[0] and tuple(args[1]) == expected:
            return
    if event == 'subprocess.Popen' and _execution_process.get() is not None:
        if args[0] == '/usr/bin/python3' and tuple(args[1]) == _execution_process.get():
            return
    if _planning_read.get():
        if event == "socket.__new__" and args[1] == 2 and args[2] == 1:
            return
        if event == "socket.connect" and args[1] == ("127.0.0.1", 18766):
            return
        if event == "socket.getaddrinfo" and args[:2] == ("127.0.0.1", 18766):
            return
    # Stage 3.2: one literal loopback destination inside the fixed GET reader.
    if _bridge_read.get():
        if event == "socket.__new__" and args[1] == 2 and args[2] == 1:
            return
        if event == "socket.connect" and args[1] == ("127.0.0.1", 18765):
            return
        if event == "socket.getaddrinfo" and args[:2] == ("127.0.0.1", 18765):
            return
    if (event in {"subprocess.Popen", "os.system", "os.fork", "os.forkpty",
                  "os.exec", "os.posix_spawn", "pty.spawn", "socket.connect",
                  "socket.bind", "socket.getaddrinfo", "socket.sendto", "socket.sendmsg"}
            or event.startswith("os.spawn")):
        raise BoundaryViolation()
    # Only local AF_UNIX sockets needed by the async event loop are permitted.
    if event == "socket.__new__" and args[1] != 1:
        raise BoundaryViolation()
    if event == "import" and args[0].split(".", 1)[0] in FORBIDDEN_IMPORT_ROOTS:
        raise BoundaryViolation()


def install_readonly_boundary():
    global _installed
    if not _installed:
        sys.addaudithook(_audit)
        _installed = True
