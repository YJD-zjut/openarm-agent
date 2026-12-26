import unittest
from rua_r06.archive_context import retain


class Isolation(unittest.TestCase):
    def test_only_bound_unknown_in_restricted_wire(self):
        wire = dict(messages=[dict(role='system',content='fixed'),dict(role='user',content='task')],
                    tools=[dict(function=dict(name=n)) for n in ('past_view','last_receipt')])
        evidence = dict(execution='x',reported_first='lost',secret='private')
        report = dict(execution_permission=False,evidence=evidence)
        receipt = dict(status='unknown',execution='x',unverified_backend_report=report)
        d = dict(receipt=receipt)
        updated = retain(wire,d)
        self.assertIn('lost',str(updated))
        self.assertNotIn('private',str(updated))
        self.assertEqual(wire['messages'][0]['content'],'fixed')
        self.assertIs(retain(updated,d),updated)
        for change in [dict(status='interrupted'),dict(execution='y'),
                       dict(unverified_backend_report=dict(report,execution_permission=True))]:
            self.assertIs(retain(wire,dict(receipt=dict(receipt,**change))),wire)
        wire['tools'].append(dict(function=dict(name='move')))
        self.assertIs(retain(wire,d),wire)
