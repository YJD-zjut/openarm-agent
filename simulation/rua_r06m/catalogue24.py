"""Exercise exact catalogue mixin on isolated S023 original, no live session."""
from .contrast14 import SRC,OUT,load
from hashlib import sha256
from copy import deepcopy
import sys,json,runpy
p=SRC/'e395f054_catalogue.py'
assert sha256(p.read_bytes()).hexdigest()=='b4427e69f91f126108b5d39a85590903b33177e2336f8d8c433609af57338e17'
sys.path.insert(0,str(SRC/'2dbccfce'))
m=runpy.run_path(str(p))
c=load('R06S023')
raw=c['content']['r06-memory/S023.jsonl']
path=OUT/'copy.jsonl'
path.write_bytes(raw)
wire=json.loads(c['content'][c['run']+'/1.wire'])
baseline=wire['tools']
class Base:
    memory_path=path
    @property
    def model_tools(self):return baseline
class Probe(m['Catalogue'],Base):pass
expected=deepcopy(baseline)
reader=Probe()
first=reader.model_tools
def change(tools):
    pair,=[(a['function'],b['function']) for a,b in zip(baseline,tools,strict=True) if a!=b]
    a,b=pair
    assert a['name']=='query_memory' and dict(a,description=b['description'])==b
    return b['description'].removeprefix(a['description'])
note=change(first)
assert 'release (2)' in note
m['Memory'](path).record('SECRET_TEXT',dict(operation='SECRET_TAG'),dict(source='SECRET_SOURCE'))
assert reader.model_tools==first and baseline==expected
next_note=change(Probe().model_tools)
assert '3 historical records' in next_note and 'SECRET' not in next_note
off=Probe()
off.memory_path=None
assert off.model_tools==expected
report=dict(journal=sha256(raw).hexdigest(),total=len(first),note=note,after_new_session=next_note)
print(report)
(OUT/'result.json').write_text(json.dumps(report,indent=2))
