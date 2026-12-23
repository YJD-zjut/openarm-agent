"""Actual recorded native batches through newly integrated parser, zero dispatch."""
import json,hashlib
from pathlib import Path
from rua_r05.plan_image_view import PlanImageMixin
from rua_r05.sensors import SensorSession
class Actual(PlanImageMixin,SensorSession):pass
root=Path('runs/55dcfd803a3c432dbf9a158cd9d343e1')
out=[]
for i,snapshot,diagnostic in [(42,{'snapshot_id':'6c286c6b8ecf429c909a2ae136b015a8'},None),(67,None,{'status':'unknown'})]:
 raw=(root/f'{i}.response').read_bytes();choice=json.loads(raw)['choices'][0]
 s=object.__new__(Actual);s.diagnostic=diagnostic;s.unknown=bool(diagnostic);s.readonly=bool(diagnostic);s.snapshot=snapshot
 got=s.parse_calls(choice,snapshot,spatial=True)
 assert [n for _,n,_ in got]==[c['function']['name']for c in choice['message']['tool_calls']]
 assert s.unknown==bool(diagnostic) and s.readonly==bool(diagnostic) and s.snapshot==snapshot
 out.append(dict(turn=i,response_sha256=hashlib.sha256(raw).hexdigest(),parsed=got))
print(json.dumps(dict(source=root.name,cases=out,models=0,physics_steps=0,scope='Actual source parser only; earlier D149 real projection unchanged. No image delivery to S028, no execution or reconciliation.'),indent=2))
