import json
import tempfile
import unittest
from pathlib import Path
from rua_r06.release_boundary_audit import summarize


class ReleaseBoundaryAuditTest(unittest.TestCase):
    def make_run(self, *, unknown=True):
        root = Path(tempfile.mkdtemp())
        (root / 'control').mkdir()
        (root / 'evaluation').mkdir()
        status = 'unknown' if unknown else 'segment_finished'
        first = {'sample': [1, 2], 'reason': 'release support lost'} if unknown else None
        audit = {'action': 'release', 'cmd': {'grip': -1}, 'start': 10, 'end': 12,
                 'error': 'contact_latch' if unknown else '',
                 'receipt': {'execution': 'run/1', 'status': status, 'steps': 2, 'first': first}}
        (root / 'control/audit.jsonl').write_text(json.dumps(audit) + '\n')
        frame = {'key': ['run/1', 'body'], 'index': [1, 2], 'fingers': [],
                 'objects': {'19': {'links': [1]}}, 'terminal': True}
        (root / 'evaluation/a11.jsonl').write_text(json.dumps(frame) + '\n')
        return root

    def test_unknown_terminal_observation_is_not_stability_proof(self):
        out = summarize(self.make_run(unknown=True))
        self.assertTrue(out['receipt']['unknown'])
        self.assertFalse(out['terminal_observation']['stability_claim_allowed'])
        self.assertTrue(out['terminal_observation']['contact_pairs_empty_is_not_gripper_state'])
        self.assertTrue(out['terminal_observation']['preceded_by_guard_anomaly'])


    def test_missing_contact_field_is_unknown_not_empty(self):
        root = self.make_run(unknown=True)
        frame = json.loads((root / 'evaluation/a11.jsonl').read_text())
        frame.pop('fingers')
        (root / 'evaluation/a11.jsonl').write_text(json.dumps(frame) + "\n")
        out = summarize(root)
        self.assertIsNone(out['terminal_observation']['contact_pairs_empty_observation'])

    def test_ambiguous_or_incomplete_samples_are_not_terminal(self):
        root = self.make_run()
        path = root / 'evaluation/a11.jsonl'
        frame = json.loads(path.read_text())
        partial = dict(frame, terminal=False)
        other = dict(partial, key=['run/1', 'other'])
        for rows in ([partial], [frame, frame], [frame, partial], [other, frame]):
            with self.subTest(rows=rows):
                path.write_text(''.join(json.dumps(r)+'\n' for r in rows))
                self.assertIsNone(summarize(root)['terminal_observation'])

    def test_confirmed_release_has_no_prior_guard_anomaly(self):
        out = summarize(self.make_run(unknown=False))
        self.assertFalse(out['receipt']['unknown'])
        self.assertFalse(out['terminal_observation']['stability_claim_allowed'])
        self.assertTrue(out['terminal_observation']['contact_pairs_empty_is_not_gripper_state'])
        self.assertEqual(out['terminal_observation']['stability_evidence_status'], 'not_assessed_by_this_audit')


if __name__ == '__main__':
    unittest.main()
