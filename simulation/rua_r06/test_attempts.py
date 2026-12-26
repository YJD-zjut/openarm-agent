"""Offline window boundaries and receipt provenance, with no body writes."""
import unittest
from unittest.mock import patch
from rua_r06.attempts import measure


class Attempts(unittest.TestCase):
    def fixture(self):
        events=[dict(kind='decision',id='d',intent=dict(call_id='q')),
                dict(kind='execution',id='x',decision='d'),
                dict(kind='dispatch',execution='x',cmd=dict(grip=1)),
                dict(kind='receipt',call_id='q',result=dict(execution='x',status='unconfirmed'))]
        rows=[dict(key=('init',0),terminal=True,tcp=[0,0,0],fingers=[]),
              dict(key=('x',1),terminal=False,fingers=[('left',19,True)]),
              dict(key=('x',2),terminal=True,fingers=[('right',21,True)])]
        return events,rows

    def test_object_binding_and_unknown(self):
        events,rows=self.fixture()
        for body in (19,21):
            with patch('rua_r06.attempts.placement',return_value={'measured':True}) as p:
                result,=measure(events,events,rows,'goal',body)
                self.assertEqual(result['target_contact_samples'],1)
                self.assertEqual(result['status'],'unconfirmed')
                self.assertEqual(result['goal'],'goal')
                p.assert_called_once_with(rows,body)

    def test_receipt_does_not_attest_other_execution(self):
        events,rows=self.fixture()
        events[-1]['result']['execution']='other'
        with self.assertRaisesRegex(ValueError,'receipt'):
            measure(events,events,rows,'goal',21)

    def test_next_close_splits_span(self):
        events,rows=self.fixture()
        for i,e in enumerate(events):e.setdefault('id',f'event{i}')
        events.extend([dict(kind='decision',id='d2',intent=dict(call_id='q2')),
                       dict(kind='execution',id='y',decision='d2'),
                       dict(kind='dispatch',execution='y',cmd=dict(grip=1)),
                       dict(kind='receipt',call_id='q2',result=dict(execution='y',status='motion_completed'))])
        for i,e in enumerate(events):e.setdefault('id',f'event{i}')
        for row in rows:row.setdefault('tcp',[0,0,0])
        rows.append(dict(key=('y',3),terminal=True,fingers=[]))
        with patch('rua_r06.attempts.placement',return_value={}) as p:
            a,b=measure(events,events,rows,'goal',21)
            self.assertEqual(a['samples'],2)
            self.assertEqual(b['samples'],1)
            self.assertEqual(p.call_args_list[0].args[0],rows[:3])
            self.assertEqual(p.call_args_list[1].args[0],rows[2:])


if __name__=='__main__':unittest.main()


class UnverifiedSamples(unittest.TestCase):
    def test_every_body_is_named_without_guessing_the_target(self):
        from rua_r06.quarantine import raw_sample
        for keys in (('19','21'),('21','19'),('19',),('42',)):
            objects={k:dict(links=[1] if k=='21' else [],clearance=int(k)/1000)
                     for k in keys}
            out=raw_sample(dict(time=1,index=[6,10],error='unverified',
                                fingers=[],objects=objects))
            self.assertEqual(out['objects'],objects)
            self.assertNotIn('clearance',out)
            self.assertNotIn('links',out)
            self.assertEqual(out['error'],'unverified')
