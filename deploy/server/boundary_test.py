"""Offline native Processor and one-call boundary regressions. No weights or actuation."""
import json,sys,unittest,base64
from pathlib import Path
from native21 import parse_turn,boundaries,inputs
from transformers import AutoProcessor
D=Path(__file__).resolve().parent
path=Path(sys.argv.pop(1))
fixture=json.loads((D/'p33_boundary.json').read_text())
tools=fixture['tools']
def call(name,args):
 return '<tool_call>\n<function='+name+'>\n'+''.join('<parameter='+k+'>\n'+v+'\n</parameter>\n' for k,v in args.items())+'</function>\n</tool_call>'
class Boundary(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.proc=AutoProcessor.from_pretrained(path,local_files_only=True)
  cls.tok=cls.proc.tokenizer
  cls.stops=boundaries(cls.tok,248044)
  assert cls.stops[248059]=='</tool_call>' and cls.stops[248046]=='<|im_end|>'
 def turn(self,text):
  ids=self.tok.encode(text,add_special_tokens=False)
  end=next(i for i,t in enumerate(ids) if t in self.stops)
  raw=self.tok.decode(ids[:end+1],skip_special_tokens=False,clean_up_tokenization_spaces=False)
  return parse_turn(raw,self.stops[ids[end]],tools)
 def test_p33(self):
  raw=fixture['raw']
  self.assertRaises(ValueError,parse_turn,raw,'</tool_call>',tools)
  # Real local output plus server case reconstructed from reported fields.
  for snap,box,text in [('275af5ff48bc4a649cb332e140735121',[0,600,200,800],raw),
    ('ad2a215c4b084cf484433aca84da24f2',[100,500,200,600],raw.replace('275af5ff48bc4a649cb332e140735121','ad2a215c4b084cf484433aca84da24f2').replace('[0, 600, 200, 800]','[100,500,200,600]').replace('chocolate_pudding_001','chocolate_pudding'))]:
   c,=self.turn(text)['tool_calls']
   self.assertEqual(c['function']['name'],'locate_object')
   self.assertEqual(json.loads(c['function']['arguments']),dict(snapshot_id=snap,camera='agentview',query='chocolate pudding',box=box))
 def test_roles(self):
  self.assertEqual(self.turn('unknown<|im_end|><|im_start|>user')['content'],'unknown')
  for s in ['<tool_response>ok','<|im_start|>user','<tool_call><|im_end|>','<tool_call>broken</tool_call>',call('locate_object',{})]:
   with self.assertRaises(ValueError):self.turn(s)
 def test_feedback(self):
  msg=self.turn(fixture['raw']);msg['tool_calls'][0]['id']='t0'
  pics=[dict(type='image_url',image_url=dict(url='data:image/png;base64,'+base64.b64encode((D/'desktop'/('1810_10_'+c+'.png')).read_bytes()).decode())) for c in ['agentview','robot0_eye_in_hand']]
  for response in [{'id':'measured_178'}, {'error':'empty_segmentation'}]:
   history=[dict(role='user',content=[dict(type='text',text='Locate pudding')]+pics),msg,dict(role='tool',tool_call_id='t0',content=json.dumps(response))]
   x,templ,n=inputs(self.proc,dict(messages=history,tools=tools))
   self.assertEqual(n,2)
   self.assertIn('</tool_call><|im_end|>',templ)
   self.assertIn('<tool_response>\n'+json.dumps(response),templ)
   self.assertNotIn('chocolate_pudding_001',templ)
   self.assertEqual(templ.count('275af5ff48bc4a649cb332e140735121'),1)
   self.assertIn('[0, 600, 200, 800]',templ)
   self.assertEqual(msg['tool_calls'][0]['function']['arguments'].__class__,str)
 def test_complex(self):
  q='带空格的 query = 值\n第二行'
  xml=call('locate_object',dict(snapshot_id='0001',camera='agentview',box='[0, 1, 999, 1000]',query=q))
  a=json.loads(self.turn(xml)['tool_calls'][0]['function']['arguments'])
  self.assertEqual(a['query'],q);self.assertEqual(a['snapshot_id'],'0001');self.assertEqual(a['box'],[0,1,999,1000])
  for bad in [xml.replace('[0,','[nan,'),xml.replace('=query','=camera'),xml.replace('=camera','=fake')]:
   with self.assertRaises((ValueError,KeyError)):self.turn(bad)
if __name__=='__main__':unittest.main()
