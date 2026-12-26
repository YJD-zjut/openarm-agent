import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from rua_r06.memory_catalogue import Catalogue, describe
from rua_r05.memory import Memory


class Base:
    @property
    def model_tools(self):
        return [dict(function=dict(name=n,description='original')) for n in ('move','query_memory')]


class Indexed(Catalogue,Base):
    pass


class TestCatalogue(unittest.TestCase):
    def test_unchanged_actions_no_content_or_unknown_tags(self):
        original=Base().model_tools
        self.assertIs(describe(original,[],0),original)
        updated=describe(original,['release','secret',['observe']],3)
        self.assertIs(updated[0],original[0])
        self.assertNotIn('secret',str(updated))
        self.assertIn('release (1)',str(updated))
        self.assertNotIn('release',str(original))

    def test_initial_inventory_not_final_journal(self):
        with TemporaryDirectory() as d:
            s=Indexed()
            s.memory_path=Path(d)/'journal'
            m=Memory(s.memory_path)
            m.record('secret',dict(operation='release'),{})
            tools=s.model_tools
            self.assertNotIn('secret',str(tools))
            self.assertIn('release (1)',str(tools))
            m.record('anything',dict(operation='move'),{})
            self.assertEqual(s.model_tools,tools)
