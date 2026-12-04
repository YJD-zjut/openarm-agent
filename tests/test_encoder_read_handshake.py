import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from encoder_read_handshake import Handshake

class Tests(unittest.TestCase):
    def prepared(self):
        h=Handshake('round1')
        self.assertEqual(h.prepare('round1','r1',1,80,1.,dict(t=.999,state=1,q_code=32737))['kind'],'READY')
        return h

    def test_both_arrival_orders_and_echo(self):
        for early in (True,False):
            h=self.prepared()
            send=lambda:h.submitted('round1','r1',True,1.001,1.002,1.005)
            reply=lambda:h.reply(17,bytes.fromhex('01003350006d39bc'),1.003,1.005)
            if early: reply();send()
            else: send();reply()
            self.assertEqual(h.feedback(1,1,32737,1.006,1.006)['kind'],'DONE')
            h.echo(0x7ff,bytes.fromhex('0100335000000000'),1.007)
            self.assertEqual(len(h.results),1)

    def test_no_done_without_success_or_post_feedback(self):
        h=self.prepared();h.reply(17,bytes.fromhex('01003350006d39bc'),1.003,1.003)
        self.assertIsNone(h.feedback(1,1,32737,1.004,1.004))
        with self.assertRaises(RuntimeError):h.tick(1.101)
        with self.assertRaises(RuntimeError):h.prepare('round1','r2',1,81,1.102,dict(t=1.102,state=1))

    def test_failed_send_wrong_session_duplicate_and_wrong_reply(self):
        actions=[lambda h:h.submitted('round1','r1',False,1.001,1.002,1.003),
                 lambda h:h.submitted('wrong','r1',True,1.001,1.002,1.003),
                 lambda h:h.reply(18,bytes.fromhex('02003350006d39bc'),1.003,1.003)]
        for action in actions:
            with self.assertRaises(RuntimeError):action(self.prepared())
        h=self.prepared();h.submitted('round1','r1',True,1.001,1.002,1.003)
        with self.assertRaises(RuntimeError):h.submitted('round1','r1',True,1.001,1.002,1.004)

if __name__=='__main__':unittest.main()
