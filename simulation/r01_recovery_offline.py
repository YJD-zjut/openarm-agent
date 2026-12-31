"""R01 A: no network, generation or integration. Run from simulation/.
Synthetic count is only for protocol tests; never validates tokenizer parity.
"""
import ast
import runpy
import socket
from pathlib import Path
from unittest.mock import patch

import mujoco
import numpy as np
from scipy.spatial.transform import Rotation as R
from r02_motion_criteria import reached
import r01_a11


def synthetic_count(wire, audit):
    assert wire["model"] == "qwen4" and wire["max_tokens"] == 4096
    audit.update(expected=100, synthetic=True)
    return 100


def endpoint():
    # Exercise the actual loop including its else suite; stub only plant and servo.
    tree = ast.parse(Path("panda11.py").read_text())
    loop, = [n for n in ast.walk(tree) if isinstance(n, ast.For)
             and ast.unparse(n.iter) == "range(54)" and n.orelse]
    block = compile(ast.Module(body=[loop], type_ignores=[]), "panda11.py", "exec")
    for at, mm, angle, expected in [(53, 0, 0, ""), (54, 2.99, .0449, ""),
                                     (54, 3.01, 0, "endpoint_residual"),
                                     (54, 0, .0451, "endpoint_residual")]:
        from types import SimpleNamespace
        calls = []
        def state():
            done = len(calls) >= at
            return dict(eef=np.array([mm/1000 if done else .1, 0., 0.]),
                        quat=R.from_rotvec([0., 0., angle if done else 0.]).as_quat())
        scope = SimpleNamespace(post54=False)
        servo = SimpleNamespace(propose=lambda delta: (None, np.zeros(3)),
                                record=lambda *args: None)
        context = dict(reached=reached,np=np, R=R, target=np.zeros(3), rot=R.identity(), state=state,
                       d46=True, brake=None, directed=False, pulse=False, cmd={}, paced=False, support_mode=False, history=[], step=calls.append, servo=servo,
                       scope=scope, error="", g=-1.)
        exec(block, context)
        assert (len(calls), context["error"], scope.post54) == (at, expected, bool(expected))
        print("synthetic endpoint", at, mm, angle, expected or "reached")


def receipt():
    import json
    import tempfile
    from r01_d046_test import Fake
    for field in ("audit_hash", "supported", "opposed_recent", "missing", "integer", "extra"):
        with tempfile.TemporaryDirectory() as tmp:
            arm = Fake(tmp)
            session = r01_a11.Local(arm, "S5")
            dispatch = arm.dispatch_checked
            def altered(*args):
                proof = dispatch(*args)
                if field == "audit_hash":
                    proof[field] = "0"*64
                else:
                    facts = json.loads(str(arm.data["contact_facts"]))
                    if field == "missing": del facts["supported"]
                    elif field == "integer": facts["supported"] = 0
                    elif field == "extra": facts["unexpected"] = True
                    else: facts[field] = not facts[field]
                    arm.data["contact_facts"] = np.array(json.dumps(facts))
                return proof
            move = dict(frame="world", xyz_m=[-.1, -.238, .22], yaw_world_rad=0)
            with patch.object(arm, "dispatch_checked", altered):
                result = session.actor("first", "move", move)
            print("mutated", field, result["status"])
            if field in ("audit_hash", "supported", "opposed_recent", "missing", "integer", "extra"):
                assert session.unknown and result["status"] == "unknown"
                for name, args in (("read_body_state", {}), ("observe", {}), ("move", move)):
                    assert session.actor(name, name, args)["status"] == "unknown"
                assert arm.moves == 1
                print("unknown blocked reads and redispatch")
            session.close()


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with patch.object(socket.socket, "connect", side_effect=AssertionError("network")), \
         patch.object(mujoco, "mj_step", side_effect=AssertionError("physics")), \
         patch.object(r01_a11, "count", synthetic_count):
        endpoint()
        receipt()
        for path in ("r01_a11_test.py", "r01_d046_test.py"):
            print(path, "fake transport and count")
            runpy.run_path(path, run_name="__main__")
