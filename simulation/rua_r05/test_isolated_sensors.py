"""Historical visual feedback survives isolation; no new observation or permission."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import PropertyMock, patch

from rua_r05.sensors import SensorSession
from rua_r05.workspace import Session


class IsolatedHistory(unittest.TestCase):
    def session(self, root):
        s = object.__new__(SensorSession)
        s.diagnostic = dict(receipt={'status': 'unknown'}, physical_stop='not established')
        s.readonly = s.unknown = True
        s.snapshot = None
        s.seen = set()
        s.source = 'autonomous'
        s.arm = SimpleNamespace(run=root)
        s.event = lambda *a, **kw: None
        return s

    def test_tool_remains_available_beside_original_isolation_tools(self):
        s = self.session(Path('.'))
        old = [{'function': {'name': 'last_receipt'}}, {'function': {'name': 'past_view'}}]
        with patch.object(Session, 'model_tools', new_callable=PropertyMock, return_value=old):
            self.assertEqual([t['function']['name'] for t in s.model_tools],
                             ['last_receipt', 'past_view', 'sensor_history'])
        self.assertTrue(s.unknown and s.readonly)

    def test_unknown_can_list_archive_but_invalid_or_missing_read_not_dispatched(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            s = self.session(root)
            (root/'r05-frame-35.npz').touch()
            self.assertEqual(s.actor('a', 'sensor_history', {})['steps'], [35])
            for i, args in enumerate(({'step': True}, {'step': -1}, {'step': 40}, {'live': True})):
                r = s.actor('n'+str(i), 'sensor_history', args)
                self.assertEqual(r['status'], 'not_started')
                self.assertFalse(r['dispatched'])
            with self.assertRaises(ValueError):
                s.actor('a', 'sensor_history', {})
            self.assertTrue(s.unknown and s.readonly)
            self.assertIsNone(s.snapshot)
            self.assertEqual(s.diagnostic['physical_stop'], 'not established')
            # The fake body deliberately has no frame/dispatch method.

    def test_real_motion_tool_still_uses_inherited_isolation_handler(self):
        s = self.session(Path('.'))
        with patch.object(Session, 'actor', return_value={'status': 'not_started'}) as inherited:
            r = s.actor('move', 'move', {'frame': 'world', 'xyz_m': [0, 0, .1]})
            self.assertEqual(r['status'], 'not_started')
            inherited.assert_called_once()
        self.assertTrue(s.unknown and s.readonly)


if __name__ == '__main__':
    unittest.main()
