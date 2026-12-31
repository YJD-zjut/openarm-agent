"""Verify the *actual* wire changes against pre-existing OF044/046/047 turns."""
import json
from copy import deepcopy
from pathlib import Path
from unittest import TestCase
from .prior import archive
from .lamp_probe import inputs
from .desktop import hashes


class Series(TestCase):
    def test_actual_requests(self):
        for tag in ['044','046','047']:
            choices,ref=inputs(tag)
            source=Path('runs')/ref['run']
            hist=json.loads((source/'history.json').read_bytes())
            end=len(choices['archive']['messages'])
            part=hist[:end]
            # Only the original public tool responses, up to this decision.
            replies={m['tool_call_id']:json.loads(m['content']) for m in part if m['role']=='tool'}
            before=deepcopy((part,replies))
            old=archive(part,replies)
            new=archive(part,replies,keep_series=True)
            self.assertEqual(old,choices['archive']['messages'])
            self.assertEqual(new,choices['patch']['messages'])
            self.assertNotEqual(new,old)
            self.assertEqual(hashes(old),hashes(new))
            self.assertEqual((part,replies),before)
            j,=[k for k,(a,b) in enumerate(zip(old,new,strict=True)) if a!=b]
            self.assertEqual(old[j]['role'],'tool')
            msg=json.loads(new[j]['content'])
            seq=msg.pop('sequence')
            self.assertEqual(msg,json.loads(old[j]['content']))
            self.assertEqual(seq['samples'][0][1],ref['source'])
            self.assertNotIn('uncommitted',msg)
