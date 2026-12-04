"""Regression for the observed SIGINT/invalid ROS context evidence loss; no ROS/CAN."""
import json,sys,tempfile
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts'))
from cartesian_guard_recording import finish_guard
class Bus:
    closed=False
    def close(self):self.closed=True

def invalid_context():raise RuntimeError('ROS context invalid (injected)')
with tempfile.TemporaryDirectory() as directory:
    output=Path(directory);bus=Bus()
    watch=SimpleNamespace(rows=[{'t':1.,'id':17,'data':'1100007ff7ff0000'}],count=1,events=[])
    finish_guard(output,watch,{'reason':'injected receive fault'},'right',bus,invalid_context,invalid_context)
    assert bus.closed
    assert json.loads((output/'raw_can.jsonl').read_text())==watch.rows[0]
    assert json.loads((output/'outcome.json').read_text())['fault']['reason']=='injected receive fault'
    assert len(json.loads((output/'cleanup.json').read_text())['errors'])==2
print('PASS: raw evidence survives invalid ROS context in publication and cleanup; no CAN/ROS I/O')
