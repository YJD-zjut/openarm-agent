import unittest
from types import SimpleNamespace
from pathlib import Path
from rua_r07cm.provenance import SensorProvenance
from rua_r07cm.gallery import HistoryGallery
from rua_r06.latest import Latest

class Sink:
    def event(self,kind,**data): self.log.append((kind,data))
class Audit(SensorProvenance,HistoryGallery,Latest,Sink):
    arm=SimpleNamespace(run=Path("fixture"))

class TestSources(unittest.TestCase):
    def test_coalesced(self):
        row=dict(run='fixture',step=5,capture_ns=12,received_ns=21,evidence='sha256:'+'a'*64)
        window=dict(start=1,end=10,seen=[5,10],started_ns=10,returned_ns=20,
                    stages=[],execution='exe',task='producer',call_id='call')
        for records,valid in [([row],True),([row,row],False),([dict(row,run='other')],False),
                              ([dict(row,capture_ns=20)],False),([dict(row,received_ns=11)],False)]:
            s=Audit()
            s.log=[]
            s.event('latest_window',capture_records=records,**window)
            self.assertEqual(len(s.log),1)
            key=('fixture',5,row['evidence'],12)
            self.assertEqual(getattr(s,'_gallery_origins',{}).get(key),
                             dict(task='producer',call_id='call') if valid else None)
            self.assertFalse(getattr(s,'extra',None))
