"""Actual simulator contracts using no robot and no actuator."""
import json,sys,unittest
from pathlib import Path
from types import SimpleNamespace
from jsonschema import validate,ValidationError
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parents[1]/'simulation'))
from bridge11 import Arm
from trial11 import PandaTask
from native21 import parse
fixture=json.loads((D/'p33_boundary.json').read_text())
class Contract(unittest.TestCase):
 def test_bad_geometry(self):
  schema=next(t['function']['parameters'] for t in fixture['tools'] if t['function']['name']=='locate_object')
  xml=fixture['raw'].split('</tool_call>')[0]+'</tool_call>'
  for box in ('[0,600,200,1001]','[0,600,200]','[0,"600",200,800]'):
   msg=parse(xml.replace('[0, 600, 200, 800]',box),fixture['tools'])
   with self.assertRaises(ValidationError):validate(json.loads(msg['tool_calls'][0]['function']['arguments']),schema)
 def test_ids(self):
  s=SimpleNamespace(snap='fresh',ops=1,items={},plans={},carry=None)
  with self.assertRaisesRegex(ValueError,'stale'):Arm.measure(s,'agentview','q',[1,2,3,4],'old')
  with self.assertRaises(KeyError):Arm.preview(s,'chocolate_pudding')
  with self.assertRaisesRegex(ValueError,'invalid_plan'):PandaTask.call(None,s,'execute_grasp_attempt',dict(preview_id='fiction'),{})
  with self.assertRaisesRegex(ValueError,'mismatch'):PandaTask.call(None,s,'execute_grasp_attempt',dict(preview_id='fiction',after_operation=0),{})
if __name__=='__main__':unittest.main()
