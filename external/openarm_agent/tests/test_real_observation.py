import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from openarm_agent.agent import run
from openarm_agent.bridge import RobotSnapshot


class RealObservationTests(unittest.TestCase):
    def test_real_input_is_forwarded_and_execution_stays_local(self):
        image = b"jpeg-fixture"
        joints = {"position": [0] * 7}

        class ReadOnlyBridge:
            def observe(self, *, timeout):
                if timeout != 5.0:
                    raise AssertionError(timeout)
                return RobotSnapshot("fixture", datetime.now(timezone.utc),
                                     {"joint_state": joints}, {"d435": image}, [])

        def decision(prompt, schema, *, images):
            self.assertEqual(images, [image])
            self.assertIn(str(joints), prompt)
            return {"skill": "observe", "object_id": "red_block",
                    "visibility": "uncertain", "next_step": "collect_observation", "localization_status": "no_candidate", "evidence": "需补充深度。"}, 1

        with tempfile.TemporaryDirectory() as directory:
            trace = run("判断红色方块是否可抓取", real_observation=True, decision=decision,
                        bridge=ReadOnlyBridge(), log_dir=Path(directory))
            self.assertEqual(trace["final_result"], "read_only_drill_complete")
            self.assertEqual(trace["skill_calls"][0]["expected_revision"], "fixture")
            self.assertEqual(trace["skill_results"], [{"simulated": True, "ok": True}])
            self.assertTrue(all(trace["validation"].values()))
            self.assertEqual(trace["communication"], [])

    def test_adapter_preserves_same_frame_candidate_and_rejects_stale_one(self):
        import io
        import json
        from unittest.mock import Mock

        from openarm_agent.observation_client import ObservationClient

        candidate = {
            "object_id": "red_block", "frame_id": "openarm_body_link0",
            "center_base_xyz_m": [0.325, -0.013, 0.321],
            "quality": {"num_points": 1274}, "received_unix_ns": 100,
            "base_frame_verified": False, "usable_for_motion": False,
        }
        payload = {
            "image": {"received_unix_ns": 100, "encoding": "jpeg", "data_base64": "/9g="},
            "joint_state": {"stamp_ns": 99, "name": [str(i) for i in range(7)],
                            "position": [0] * 7},
            "detections": [candidate],
        }
        client = ObservationClient(camera="d415")
        client.opener = Mock()
        client.opener.open.side_effect = lambda *args, **kwargs: io.BytesIO(
            json.dumps(payload).encode()
        )
        self.assertEqual(client.observe(timeout=5.0).detections, [candidate])
        candidate["received_unix_ns"] = 101
        with self.assertRaisesRegex(ValueError, "timestamp"):
            client.observe(timeout=5.0)
