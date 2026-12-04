import tempfile
import unittest
from pathlib import Path

from openarm_agent.agent import run
from openarm_agent.perception import Scene
from openarm_agent.schemas import Skill
from openarm_agent.skills import MockExecutor

GOAL = {"object_id": "green_block", "destination_id": "yellow_box", "relation": "inside"}


class AgentTests(unittest.TestCase):
    def test_failure_recovery(self):
        actions = iter(("observe", "approach", "grasp", "observe", "approach", "grasp",
                        "lift", "move", "place", "verify"))

        def decision(prompt, schema):
            if "skill" not in schema["properties"]:
                return GOAL, 1
            return {"skill": next(actions)}, 1

        with tempfile.TemporaryDirectory() as directory:
            result = run("把绿色方块放进黄色盒子", fail_grasp_once=True,
                         decision=decision, log_dir=Path(directory))
            self.assertEqual(result["final_result"], "success")
            self.assertEqual(result["failure_type"], "grasp_slip")
            self.assertEqual(result["recovery_actions"][0]["next_skill"], "observe")
            self.assertEqual(result["task_state"]["contents"], {"green_block": "yellow_box"})
            self.assertTrue((Path(directory) / (result["run_id"] + ".json")).exists())

    def test_precondition_and_registration(self):
        executor = MockExecutor(Scene())
        with self.assertRaises(ValueError):
            executor.execute(Skill.GRASP, GOAL)
        with self.assertRaises(ValueError):
            executor.execute("shell", GOAL)
        with self.assertRaises(ValueError):
            executor.execute(Skill.OBSERVE, {**GOAL, "object_id": "unknown"})

    def test_invalid_model_output_is_logged(self):
        with tempfile.TemporaryDirectory() as directory:
            result = run("测试", decision=lambda *_: ({"extra": "field"}, 1),
                         log_dir=Path(directory))
            self.assertEqual(result["final_result"], "agent_error")
            self.assertEqual(result["skill_calls"], [])
