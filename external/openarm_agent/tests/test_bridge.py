import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from openarm_agent.agent import run
from openarm_agent.bridge import SkillRequest
from openarm_agent.mock_gateway import MockGateway
from openarm_agent.schemas import Skill

GOAL = {"object_id": "red_block", "destination_id": "blue_box", "relation": "inside"}
REQUEST = SkillRequest("first", Skill.OBSERVE, "red_block", GOAL, {}, "0")


class BridgeTests(unittest.TestCase):
    def test_lost_reply_and_duplicate_do_not_repeat_execution(self):
        gateway = MockGateway(lose_reply_once=True)
        with self.assertRaises(TimeoutError):
            gateway.submit(REQUEST, timeout=1)
        status = gateway.status(REQUEST.request_id, timeout=1)
        self.assertTrue(status.success)
        self.assertEqual(gateway.submit(REQUEST, timeout=1), status)
        self.assertEqual(gateway.observe(timeout=1).revision, "1")
        conflict = gateway.submit(replace(REQUEST, skill=Skill.APPROACH), timeout=1)
        self.assertEqual(conflict.error, "request_id_conflict")

    def test_stale_scene_rejects_new_request(self):
        gateway = MockGateway()
        gateway.submit(REQUEST, timeout=1)
        stale = gateway.submit(replace(REQUEST, request_id="second", skill=Skill.APPROACH),
                               timeout=1)
        self.assertEqual(stale.error, "stale_revision")
        snapshot = gateway.observe(timeout=1)
        self.assertEqual(snapshot.revision, "1")
        self.assertIsNone(snapshot.robot_state["approached"])

    def test_agent_stops_when_execution_state_is_unknown(self):
        class DisconnectedGateway(MockGateway):
            def status(self, request_id, *, timeout):
                return super().status("unknown-request", timeout=timeout)

        def decision(prompt, schema):
            return ({"skill": "observe"} if "skill" in schema["properties"] else GOAL), 1

        with tempfile.TemporaryDirectory() as directory:
            result = run("把红色方块放进蓝色盒子", decision=decision,
                         bridge=DisconnectedGateway(lose_reply_once=True),
                         log_dir=Path(directory))
        self.assertEqual(result["final_result"], "execution_state_unknown")
        self.assertEqual(len(result["skill_calls"]), 1)
        self.assertEqual(result["communication"][0]["events"],
                         ["submit", "response_unavailable", "status_query"])
