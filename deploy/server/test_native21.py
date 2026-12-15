import unittest
from native21 import parse
class Calls(unittest.TestCase):
    def setUp(self):
        self.tools=[dict(function=dict(name='locate_object',parameters=dict(required=['box','id'],properties={'box':dict(type='array'),'id':dict(type='string')})))]
        self.xml='<tool_call>\n<function=locate_object>\n<parameter=box>\n[1,2,3,4]\n</parameter>\n<parameter=id>\n001\n</parameter>\n</function>\n</tool_call>'
    def test_native(self):
        import json
        msg=parse(self.xml,self.tools)
        self.assertEqual(json.loads(msg['tool_calls'][0]['function']['arguments']),{'id':'001','box':[1,2,3,4]})
        self.assertEqual(parse('unknown',self.tools)['content'],'unknown')
    def test_invalid(self):
        for text in [self.xml*2,self.xml[:-1],self.xml.replace('locate_object','unlisted'),self.xml.replace('=id','=box'),self.xml+'suffix',self.xml.replace('=box','=fake'),'']:
            with self.assertRaises((KeyError,ValueError)):parse(text,self.tools)
if __name__=='__main__':unittest.main()
