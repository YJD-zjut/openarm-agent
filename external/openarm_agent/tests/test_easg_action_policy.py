import json
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from openarm_agent.easg_action_experiment import score
from openarm_agent.easg_action_policy import EASGActionPolicy, action_errors, parse_action


ACTION = "0|+1.00,+0.00,+0.00,+2.00|+0.00,+0.00,+0.00,+0.00|+1.00"
TRANSFORM = [[0, -1, 0, 0], [1, 0, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]


class EASGActionTests(unittest.TestCase):
    def test_strict_grammar_and_semantic_bounds(self):
        for raw in (ACTION + "\n", ACTION.replace("+2.00", "2.00"),
                    ACTION.replace("+2.00", "+2.000"), "answer: " + ACTION):
            with self.subTest(raw=raw), self.assertRaisesRegex(ValueError, "syntax"):
                parse_action(raw)
        self.assertEqual(action_errors(parse_action(ACTION)), [])
        for old, new, reason in (
            ("+2.00", "+11.00", "distance_out_of_range"),
            ("+2.00", "-2.00", "distance_out_of_range"),
            ("+1.00,", "+0.50,", "invalid_direction"),
            ("+0.00|+1.00", "+0.00|+1.01", "gripper_out_of_range"),
            ("0|", "1|", "completion_with_motion"),
        ):
            with self.subTest(reason=reason):
                self.assertIn(reason, action_errors(parse_action(ACTION.replace(old, new, 1))))

    @patch.object(EASGActionPolicy, "_chat", return_value={
        "message": {"content": ACTION}, "done": True, "done_reason": "stop",
    })
    def test_fresh_stale_and_missing_calibration(self, chat):
        now = time.time_ns()
        metadata = {
            "image": {"received_unix_ns": now, "camera_serial": "test"},
            "joint_state": {"stamp_ns": now, "name": list("abcdefg"), "position": [0] * 7},
            "grounding": {"camera_serial": "test", "tcp_frame": "tcp",
                          "extrinsic_review_status": "verified", "usable_for_action": True,
                          "T_base_tcp": TRANSFORM, "T_camera_tcp": TRANSFORM},
        }
        policy = EASGActionPolicy()
        fresh = policy.predict("test", b"image", metadata, variant="A", think=False)
        self.assertIsNotNone(fresh["validated_action"])
        self.assertIsNone(fresh["executed_action"])
        self.assertFalse(chat.call_args.args[0]["think"])
        metadata["image"]["received_unix_ns"] -= 10_000_000_000
        stale = policy.predict("test", b"image", metadata, variant="A", think=True)
        self.assertTrue(stale["syntax_valid"])
        self.assertIsNone(stale["validated_action"])
        self.assertIn("observation_missing_stale_or_future", stale["observation_errors"])
        self.assertTrue(chat.call_args.args[0]["think"])

        fixture = Path(__file__).resolve().parents[1] / (
            "logs/red-plane-raw-20261126T104913Z/attempt-1-observation.json"
        )
        if fixture.exists():
            recorded = json.loads(fixture.read_text())
            image = fixture.with_name("attempt-1-d435.jpg").read_bytes()
            result = policy.predict("test", image, recorded, variant="A", think=False)
            self.assertIsNotNone(result["predicted_action"])
            self.assertIsNone(result["validated_action"])
            self.assertIn("extrinsics_unverified", result["observation_errors"])
        chat.reset_mock()
        result = policy.predict("test", None, metadata, variant="C", think=False)
        self.assertIn("metric_approach_distance_unavailable", result["input_errors"])
        chat.assert_not_called()

    def test_independent_base_frame_reference(self):
        metadata = {"revision": "capture", "grounding": {"base_frame": "base", "T_base_tcp": TRANSFORM}}
        row = {"action_errors": [], "predicted_action": {"distance_cm": 2, "direction_tcp": [1, 0, 0]}}
        reference = {"kind": "recorded_motion", "source": "test/trace", "revision": "capture",
                     "base_frame": "base", "target_base_xyz_m": [0, 0.02, 0]}
        metrics = score(row, reference, metadata)
        self.assertTrue(metrics["direction_correct"])
        self.assertTrue(metrics["scale_reasonable"])
        row["predicted_action"]["direction_tcp"] = [-1, 0, 0]
        self.assertEqual(score(row, reference, metadata)["angle_error_deg"], 180)
        self.assertEqual(score(row, dict(reference, revision="other"), metadata)["status"],
                         "reference_invalid")

    @patch.object(EASGActionPolicy, "_request")
    def test_raw_thinking_control_preserves_action_grammar(self, request):
        policy = EASGActionPolicy(raw_template=True, num_predict=2048)
        metadata = {}
        request.return_value = {"response": ACTION, "done": True, "done_reason": "stop"}
        off = policy.predict("test", b"image", metadata, variant="A", think=False)
        self.assertEqual(off["thinking_state"], "absent")
        self.assertTrue(off["syntax_valid"])
        route, payload = request.call_args.args
        self.assertEqual(route, "/api/generate")
        self.assertIn("[img-0]", payload["prompt"])
        self.assertTrue(payload["prompt"].endswith("<think>\n\n</think>\n\n"))
        self.assertEqual(payload["options"]["num_predict"], 2048)

        request.return_value["response"] = "trace</think>\n\n" + ACTION
        on = policy.predict("test", b"image", metadata, variant="A", think=True)
        self.assertEqual(on["thinking_state"], "present")
        self.assertEqual(on["raw_action"], ACTION)
        self.assertTrue(request.call_args.args[1]["prompt"].endswith("<think>\n"))
        request.return_value["response"] = "unfinished"
        partial = policy.predict("test", b"image", metadata, variant="A", think=True)
        self.assertEqual(partial["thinking_state"], "unconfirmed")
        self.assertIsNone(partial["raw_action"])
