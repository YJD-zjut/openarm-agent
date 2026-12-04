"""Association safety checks using archived payloads and synthetic timing."""
import copy
import importlib.util
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('observer', ROOT / 'generated/mit_encoder_demux_offline_20261109/observer_demux.py')
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
REG = json.loads((ROOT / 'results/mit_diagnosis_20261109/seven_joint_encoder_registers.json').read_text())['motors']


def sequence():
    rows = []
    t = 1.
    for joint in range(1, 8):
        for name in ('p_m', 'xout'):
            record = REG[str(joint)]
            for offset, ident, payload in [
                (0., 16+joint, record['feedback_before']['response_hex']),
                (.001, 0x7ff, record[name]['request_hex']),
                (.002, 16+joint, record[name]['response_hex']),
                (.003, 16+joint, record['feedback_after']['response_hex'])]:
                rows.append(dict(t=t+offset, id=ident, data=payload))
            t += .01
    return rows


def run(rows):
    session = MODULE.EncoderSession(.1, .1)
    for row in rows:
        session.feed(row['id'], bytes.fromhex(row['data']), row['t'])
    return session, session.finish(rows[-1]['t'])


class SessionTests(unittest.TestCase):
    def test_complete_and_float_preserved(self):
        _, result = run(sequence())
        self.assertTrue(result['complete'])
        self.assertEqual(result['counts'], dict(feedback=28, parameter=14, requests=14))
        self.assertEqual(result['samples'][0]['value'], REG['1']['p_m']['value'])
        self.assertLess(result['samples'][0]['before']['t'], result['samples'][0]['received'])
        self.assertGreater(result['samples'][0]['after']['t'], result['samples'][0]['received'])

    def test_late_reply_latches(self):
        rows = sequence()[:4]
        rows[2]['t'] += 1
        rows[3]['t'] += 1
        session, result = run(rows)
        self.assertEqual(result['fault'], 'reply_timeout')
        self.assertEqual(len(result['samples']), 0)
        session.feed(0x7ff, bytes.fromhex(rows[1]['data']), 3.)
        self.assertEqual(session.counts['requests'], 1)

    def test_repeat_and_overlap(self):
        for prefix, expected in [(sequence()[:4], 'overlap_or_repeated_key'),
                                 (sequence()[:2], 'overlap_or_repeated_key')]:
            row = copy.deepcopy(sequence()[1]); row['t'] = prefix[-1]['t']+.0001
            self.assertEqual(run(prefix+[row])[1]['fault'], expected)

    def test_wrong_joint_rid_and_unsolicited(self):
        for change in ('joint', 'rid', 'unsolicited'):
            rows = sequence()[:3]
            if change == 'joint': rows[2]['id'] = 18; rows[2]['data'] = '02'+rows[2]['data'][2:]
            if change == 'rid': rows[2]['data'] = rows[2]['data'][:6]+'51'+rows[2]['data'][8:]
            if change == 'unsolicited': rows.pop(1)
            self.assertEqual(run(rows)[1]['fault'], 'unexpected_parameter_reply')

    def test_nonfinite_and_missing_after(self):
        rows = sequence()[:3]
        self.assertEqual(run(rows)[1]['fault'], 'missing_feedback_after_reply')
        rows[2]['data'] = rows[2]['data'][:8]+'0000c07f'
        self.assertEqual(run(rows)[1]['fault'], 'nonfinite_parameter')

    def test_reject_write_and_nonmonotonic_time(self):
        rows = sequence()[:2]; rows[1]['data'] = rows[1]['data'][:4]+'55'+rows[1]['data'][6:]
        self.assertEqual(run(rows)[1]['fault'], 'nonallowlisted_motor_operation')
        rows = sequence()[:2]; rows[1]['t'] = .5
        self.assertEqual(run(rows)[1]['fault'], 'invalid_or_nonmonotonic_time')


if __name__ == '__main__':
    unittest.main()
