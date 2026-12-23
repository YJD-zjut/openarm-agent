"""Offline proposal against actual isolated native call; not loaded by running trial."""
import copy,difflib,json
from pathlib import Path
from rua_r05.sensors import SensorSession
from r03c import protocol
class Candidate(SensorSession):
    def parse_calls(self,choice,snapshot,*,spatial):
        old=super().parse_calls(choice,snapshot,spatial=spatial)
        if not (len(old)>1 and all(n=='invalid_batch' and a.get('error')=='unsafe concurrent actions'for _,n,a in old)):return old
        names={c['function']['name']for c in choice['message']['tool_calls']}
        if 'sensor_history'not in names or names-{'sensor_history','last_receipt','past_view'}:return old
        return protocol(choice,snapshot,spatial=spatial,additional_reads=('sensor_history',))
r=Path('runs/55dcfd803a3c432dbf9a158cd9d343e1');choice=json.loads((r/'67.response').read_bytes())['choices'][0]
s=object.__new__(Candidate)
old=super(Candidate,s).parse_calls(choice,None,spatial=True)
new=s.parse_calls(choice,None,spatial=True)
assert len(old)==2 and all(n=='invalid_batch'for _,n,_ in old)
assert [n for _,n,_ in new]==['last_receipt','sensor_history']
bad=copy.deepcopy(choice);bad['message']['tool_calls'][0]['function']=dict(name='gripper',arguments='{"command":"close"}')
assert all(n=='invalid_batch'for _,n,_ in s.parse_calls(bad,None,spatial=True))
print(json.dumps(dict(turn=67,old=old,candidate=new,mixed_motion_rejected=True,models=0,physics_steps=0,scope='Parsing only; no tool execution or delivery to current model.'),indent=2))
