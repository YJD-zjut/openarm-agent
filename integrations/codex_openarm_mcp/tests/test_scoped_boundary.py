"""Guard probes do not open a real socket or connect to a robot."""
import json
import subprocess
import sys


def test_bridge_scope_only_allows_literal_loopback_not_actions():
    code = '''
import sys
from openarm_mcp.observation_decode import preload_decoder
from openarm_mcp.contracts import install_readonly_boundary, bridge_read_scope
from openarm_mcp.errors import BoundaryViolation
preload_decoder()
install_readonly_boundary()
denied = []
def probe(label, event, args):
    try:sys.audit(event, *args)
    except BoundaryViolation:denied.append(label)
    else:raise AssertionError("Forbidden operation allowed")
with bridge_read_scope():
    sys.audit("socket.connect", None, ("127.0.0.1", 18765))
    sys.audit("socket.getaddrinfo", "127.0.0.1", 18765, 0, 1, 0)
    probe("other_port", "socket.connect", (None, ("127.0.0.1", 80)))
    probe("remote", "socket.connect", (None, ("example.com", 18765)))
    probe("dns", "socket.getaddrinfo", ("example.com", 18765, 0, 1, 0))
    probe("can", "socket.__new__", (None, 29, 3, 1))
    probe("process", "subprocess.Popen", ("command", [], None, None))
    probe("agent", "import", ("openarm_agent.agent", None, None, None, None))
    probe("executor", "import", ("task_runtime.executor", None, None, None, None))
probe("outside_scope", "socket.connect", (None, ("127.0.0.1", 18765)))
assert not any(x in sys.modules for x in ("openarm_agent.agent", "task_runtime.executor", "rclpy"))
print(len(denied))
'''
    result = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "8"
