import unittest
from native_boolean import normalize
class Checks(unittest.TestCase):
 def test_declared_boolean_only(self):
  t=[dict(function=dict(name='inspect',parameters=dict(properties=dict(flag=dict(type='boolean'),text=dict(type='string')))))]
  s='<function=inspect><parameter=flag>\nTrue\n</parameter><parameter=text>True</parameter>'
  self.assertEqual(normalize(s,t),'<function=inspect><parameter=flag>true</parameter><parameter=text>True</parameter>')
  self.assertEqual(normalize(s.replace('True','False'),t),'<function=inspect><parameter=flag>false</parameter><parameter=text>False</parameter>')
 def test_no_inference_or_eval(self):
  for s in ['<function=unknown><parameter=flag>True</parameter>','<function=inspect><parameter=flag>1</parameter>','<function=inspect><parameter=flag>__import__("os")</parameter>']:
   self.assertEqual(normalize(s,[]),s)
if __name__=='__main__':unittest.main()
