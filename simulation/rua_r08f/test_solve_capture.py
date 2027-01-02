from io import BytesIO
from tempfile import TemporaryDirectory
from pathlib import Path
import json
from hashlib import sha256
from unittest import TestCase
from .solve_capture import write_stream,END,HEADER


class ClosedStream(TestCase):
    def setUp(self):
        self.header=json.dumps(dict(roles={},geom_body=[],targets=[])).encode()+b'\n'
        self.end=HEADER.pack(0,0,0)+END.pack(0,sha256(self.header).digest())

    def test_only_clean_footer_can_commit(self):
        for raw in (self.header,self.header+self.end+b'x',
                    self.header+self.end[:-1]+bytes([self.end[-1]^1]),
                    self.header+HEADER.pack(2,0,3)):
            with TemporaryDirectory() as root:
                with self.assertRaises((EOFError,ValueError)):write_stream(BytesIO(raw),Path(root))
                self.assertFalse((Path(root)/'solve-writer.json').exists())
        with TemporaryDirectory() as root:
            write_stream(BytesIO(self.header+self.end),Path(root))
            data=json.loads((Path(root)/'solve-writer.json').read_bytes())
            self.assertEqual(data['steps'],0)
            with self.assertRaises(FileExistsError):
                write_stream(BytesIO(self.header+self.end),Path(root))

    def test_native_body_indexing_active_and_inactive(self):
        import numpy as np
        import gzip
        from .solve_capture import AXES,OBJECT
        cfg=dict(run='test',roles={1:'table'},targets=[['sample',2,3,.1]],
                 geom_body=[1,2,0],dt=.001,g=-9.81)
        start=json.dumps(cfg).encode()+b'\n'
        cols=(np.array([[0,1],[1,2]],np.int32),np.array([10,-1],np.int32),np.zeros(2,np.int32),
              np.array([-.0003,-.0001]),np.zeros((2,3)),np.stack([np.eye(3)]*2),
              np.array([[0.,0.,.981,0,0,0],[0.,0.,0.,0.,0.,0.]]))
        frames=b''
        for i,count in enumerate((0,2)):
            frames+=HEADER.pack(i,count,4)+b'test'+AXES.pack(i*.001,(i+1)*.001,0,0,0,.03,.03)
            frames+=OBJECT.pack(1,2,3,0,0)+b''.join(a[:count].tobytes()for a in cols)
        buf=start+frames
        packet=buf+HEADER.pack(2,0,0)+END.pack(2,sha256(buf).digest())
        with TemporaryDirectory() as root:
            p=Path(root)
            write_stream(BytesIO(packet),p)
            a,b=list(map(json.loads,gzip.open(p/'solve.jsonl.gz')))
            self.assertFalse(a['contacts'])
            self.assertEqual([v['role']for v in b['contacts']],['table','other'])
            self.assertEqual(b['contacts'][0]['force_N'],[0.,0.,.981])
            self.assertIsNone(b['contacts'][1]['force_N'])
            self.assertAlmostEqual(b['net_z_residual_N'],0.)
