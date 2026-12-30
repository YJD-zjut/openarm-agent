import unittest
from rua_r08.option import DescentWindow


class Base:
    model_tools = [{'function': dict(name=n, description='base', parameters={})}
                   for n in ('move', 'lower_until_support', 'release')]


class Example(DescentWindow, Base):
    pass


class DescriptionTest(unittest.TestCase):
    def test_no_permission_or_schema_change(self):
        tools = Example().model_tools
        self.assertEqual(tools, Example().model_tools)
        desc = tools[1]['function'].pop('description')
        self.assertIn('54 control steps', desc)
        tools[1]['function']['description'] = 'base'
        self.assertEqual(tools, Base.model_tools)
