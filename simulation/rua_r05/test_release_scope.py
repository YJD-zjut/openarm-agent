from copy import deepcopy
import unittest
from rua_r05.workspace import describe_release

class TestRelease(unittest.TestCase):
    def test_description_only(self):
        def make(name, options):
            return dict(function=dict(name=name,description='original',parameters=dict(
                properties=dict(release_continuity=dict(enum=options)))))
        choices=['hand_or_table','supported_open']
        tools=[make('move',choices),make('gripper',choices),make('gripper',choices[:1])]
        frozen=deepcopy(tools)
        result=describe_release(tools)
        self.assertEqual(tools,frozen)
        self.assertIn('temporary loss',result[1]['function'].pop('description'))
        frozen[1]['function'].pop('description')
        self.assertEqual(result,frozen)
