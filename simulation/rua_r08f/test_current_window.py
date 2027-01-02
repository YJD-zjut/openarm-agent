from copy import deepcopy
from hashlib import sha256
from unittest import TestCase
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path
from .current_window import preflight,count_images_in_messages
from .vision_window import VisionWindow
from .test_vision_window import series,image


class TestPressure(TestCase):
    def test_current_count_only(self):
        history,refs=series(7)
        w=VisionWindow()
        w.prompt=28168
        original,_=w.apply(history,refs,image)
        self.assertEqual(original,history)
        q=dict(messages=deepcopy(original))
        q['messages'][0]['content']+=' catalogue'
        saved=deepcopy(q)
        out,record=preflight(q,original,w,refs,image,lambda data:33200)
        self.assertTrue(record['triggered'])
        self.assertEqual(record['measured'],33200)
        self.assertEqual(count_images_in_messages(out['messages']),4)
        self.assertEqual(q,saved)
        self.assertEqual(out['messages'][0],q['messages'][0])
        self.assertEqual(out['messages'][-6:],history[-6:])
        self.assertEqual(w.prompt,28168)
        self.assertEqual(w.apply(history,refs,None)[0][1:],out['messages'][1:])

    def test_no_possible_replacement(self):
        ms,ref=series(3)
        q=dict(messages=ms)
        a,record=preflight(q,ms,VisionWindow(),ref,image,lambda data:self.fail())
        self.assertIs(a,q)
        self.assertNotIn('measured',record)
        ms,ref=series(6)
        q=dict(messages=ms)
        a,_=preflight(q,ms,VisionWindow(),ref,image,lambda data:None)
        self.assertIs(a,q)
        a,_=preflight(q,ms,VisionWindow(),ref,image,lambda data:12000)
        self.assertIs(a,q)

    def test_reuse_for_one_exact_local_input_only(self):
        from .desktop import Desktop,enc
        with TemporaryDirectory() as d,patch('rua_r08f.desktop.adapt') as count:
            count.return_value=({'model':'local'},dict(expected=100))
            model=Desktop(Path(d)/'logs')
            q=dict(messages=['one'])
            digest=lambda x:sha256(enc(x)).hexdigest()
            self.assertEqual(model.preflight(q),100)
            self.assertEqual(model.n,0)
            self.assertFalse(list(model.path.iterdir()))
            _,detail=model.local_input(q,digest(q))
            self.assertTrue(detail['precount_reused'])
            self.assertEqual(count.call_count,1)
            model.local_input(q,digest(q))
            self.assertEqual(count.call_count,2)
            model.preflight(q)
            q['messages'][0]='two'
            model.local_input(q,digest(q))
            self.assertEqual(count.call_count,4)
            model.external=True
            self.assertIsNone(model.preflight(q))
            self.assertEqual(count.call_count,4)
