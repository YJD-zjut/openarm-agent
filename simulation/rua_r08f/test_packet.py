from hashlib import sha256
from io import BytesIO
from unittest import TestCase

import numpy as np
from .packet import KEY,depth,save


class TestPacket(TestCase):
    def test_reversible_bits_and_legacy(self):
        z=np.array([0,1,0x7f800000,0xff800000,0x7fc00001,0x80000000],'<u4').view('<f4').reshape(2,3)
        for v in (z,z[:,::-1],z.T,z[:,:1]):
            for writer in (np.savez_compressed,save):
                b=BytesIO()
                writer(b,z=v,rgb=np.zeros((*v.shape,3),'u1'))
                with np.load(BytesIO(b.getvalue()),allow_pickle=False) as g:
                    self.assertEqual(depth(g).tobytes(),v.tobytes())

    def test_bad_layout_or_digest(self):
        with self.assertRaises(ValueError):save(BytesIO(),z=np.ones((2,3)))
        bad={KEY:np.ones((4,2,3),'u1'),'z_raw_sha256':sha256(b'').hexdigest(),
             'rgb':np.zeros((2,3,3),'u1')}
        with self.assertRaisesRegex(ValueError,'fingerprint'):depth(bad)
        with self.assertRaisesRegex(ValueError,'ambiguous'):depth(dict(bad,z=np.ones(1)))
        bad[KEY]=bad[KEY][:,:1]
        with self.assertRaisesRegex(ValueError,'layout'):depth(bad)

    def test_depth_only_preserves_sign_and_calibration(self):
        z=np.random.default_rng(1).bytes(640*480*4)
        b=BytesIO()
        save(b,z=np.frombuffer(z,'<f4').reshape(480,640),K=np.eye(3),T_base_camera=np.eye(4))
        with np.load(BytesIO(b.getvalue()),allow_pickle=False) as g:
            self.assertEqual(depth(g).tobytes(),z)
            self.assertTrue(np.array_equal(g['K'],np.eye(3)))
