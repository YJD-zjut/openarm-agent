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
