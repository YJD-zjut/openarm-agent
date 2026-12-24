"""Isolated preview wrapper checks; no controller, simulator stepping or inference."""
import unittest
from unittest.mock import patch
from rua_r04b.visibility import ViewBody, Event


class SearchFeedback(unittest.TestCase):
    def setUp(self):
        self.body = object.__new__(ViewBody)
        self.body.cfg = {'predict09': False}
        self.body.monitor = object()
        self.body.candidates = [dict(snapshot_id='s', stage='contact_ik', rejected='ik')]

    def invoke(self, rows, message='candidate_search_exhausted'):
        def refusal(body, *args):
            body.candidates.extend(rows)
            raise ValueError(message)
        with patch.object(Event, 'preview', refusal):
            return self.body.preview('s', 'd415', 0, fit_wrist=True)

    def test_only_current_refusals(self):
        out = self.invoke([dict(snapshot_id='s', stage=k, rejected='internal', seed=[123])
                           for k in ('approach_ik','collision','collision')])
        self.assertEqual(out['checked'], {'approach_ik':1, 'collision':2})
        self.assertEqual(out['search_evidence']['attempts'], 3)
        self.assertEqual(out['error'], 'candidate_search_exhausted')
        self.assertNotIn('internal', str(out))
        self.assertNotIn('seed', str(out))
        self.assertFalse(out['executed'])
        self.assertEqual(out['options'], [])
        self.assertEqual(self.body.cfg, {'predict09': False})

    def test_bad_provenance_does_not_invent_diagnosis(self):
        for rows in ([], [{}], [dict(snapshot_id='old',stage='contact_ik',rejected='ik')],
                     [dict(snapshot_id='s',stage='clear',rejected=None)]):
            with self.subTest(rows=rows), self.assertRaisesRegex(ValueError, 'candidate_search_exhausted'):
                self.invoke(rows)

    def test_other_errors_propagate(self):
        with self.assertRaisesRegex(ValueError, 'inconsistent_patch_reference'):
            self.invoke([], 'inconsistent_patch_reference')
        self.assertEqual(self.body.cfg, {'predict09': False})


if __name__ == '__main__':
    unittest.main()
