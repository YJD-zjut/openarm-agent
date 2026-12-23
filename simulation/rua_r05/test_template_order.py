import copy,json,unittest
from r01_template_order import align

class Order(unittest.TestCase):
    def test_only_identical_definition_permutation(self):
        tools=[dict(type='function',function=dict(name=n,parameters={},description=n)) for n in ('a','b')]
        def prompt(values):return 'system\n<tools>\n'+'\n'.join(json.dumps(t) for t in values)+'\n</tools>\nuser'
        wire=dict(tools=tools,messages=['unchanged'])
        old=copy.deepcopy(wire)
        out=align(wire,prompt(tools),prompt(tools[::-1]))
        self.assertEqual(out['tools'],tools[::-1]);self.assertEqual(wire,old)
        self.assertEqual(out['messages'],wire['messages'])
        altered=copy.deepcopy(tools);altered[0]['function']['parameters']={'new':True}
        for bad in (prompt(altered),prompt(tools)+'extra',prompt(tools[:1]),prompt(tools+tools[:1]),'no tool block'):
            with self.assertRaises(ValueError):align(wire,prompt(tools),bad)
        with self.assertRaises(ValueError):align(dict(wire,tools=tools[:1]),prompt(tools),prompt(tools[::-1]))
