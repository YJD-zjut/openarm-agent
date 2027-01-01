from unittest import TestCase
from .desktop import local_actor
from rua_r08m.e2 import Paced
from rua_r05m.session_binding import fingerprint


class LayoutRegression(TestCase):
    def test_preserves_body_capabilities(self):
        a,b=[local_actor(history='journal',geometry='seeded',fixture=k)
             for k in ('ordinary','north')]
        x,t,u,g=a.setup()
        y,v,w,h=b.setup()
        self.assertEqual(set(x),set(y))
        self.assertEqual({k for k in x if x[k]!=y[k]},{'case','objects'})
        self.assertEqual(x['objects'][0],y['objects'][0])
        self.assertEqual(x['objects'][1][2:],y['objects'][1][2:])
        self.assertEqual((t,u,g,a.system,a.writes),(v,w,h,b.system,b.writes))
        self.assertEqual(y['objects'],Paced(task=u,semantic_port=0).setup()[0]['objects'])
        self.assertNotIn("ContactClock",[c.__name__ for c in b.sim_class.__mro__])
        self.assertIs(a.sim_class.move,b.sim_class.move)
        self.assertEqual(b.digest,fingerprint(y))
        self.assertEqual(x['shapes09'],y['shapes09'])
