"""Pure historical reads remain usable after unknown; mutations stay isolated."""
import tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from rua_r05.workspace import Session
from rua_r05.assets import Assets
from rua_r05.memory import Memory
from r04b_previews import PreviewSet


class IsolatedAssets(unittest.TestCase):
    def session(self,root):
        s=object.__new__(Session)
        s.diagnostic=dict(receipt={'status':'unknown'},physical_stop='not established')
        s.unknown=s.readonly=True;s.snapshot=None;s.seen=set();s.saved={'local':[3]}
        s.source='interface test';s.arm=SimpleNamespace(run=root)
        s.event=lambda *a,**kw:None
        return s

    def test_actual_tools_and_reads_preserve_data_and_isolation(self):
        with tempfile.TemporaryDirectory()as td:
            p=Path(td);s=self.session(p);s.memory_path=p/'memory'
            Assets(p/'task-assets.jsonl').put('named',{'guess':'blue'},{'verification':'unverified'})
            Memory(s.memory_path).record('original unknown',{'body':'Panda.sim'},{'run':'old'})
            before={f.name:f.read_bytes()for f in p.iterdir()}
            names={t['function']['name']for t in s.model_tools}
            self.assertTrue({'past_view','last_receipt','read_asset','query_memory'}<=names)
            self.assertFalse({'move','workspace','save_asset','remember_experience'}&names)
            self.assertEqual(s.actor('read','read_asset',{'key':'named'})['asset']['current']['value'],{'guess':'blue'})
            self.assertEqual(s.actor('local','read_asset',{'key':'local'})['asset']['workspace']['value'],[3])
            result=s.actor('query','query_memory',{'conditions':{'body':'Panda.sim','load':'held'}})
            found=result['memory']['results'][0]
            self.assertEqual(found['condition_comparison'],{'body':'equal','load':'unknown'})
            self.assertEqual(found['applicability'],'not established')
            self.assertEqual(before,{f.name:f.read_bytes()for f in p.iterdir()})
            self.assertTrue(s.unknown and s.readonly);self.assertIsNone(s.snapshot)
            self.assertEqual(s.diagnostic['physical_stop'],'not established')
            with self.assertRaisesRegex(ValueError,'duplicate'):s.actor('read','read_asset',{})

    def test_mutations_and_motion_keep_inherited_isolation(self):
        s=self.session(Path('.'))
        for tool in ('move','workspace','save_asset','remember_experience'):
            with patch.object(PreviewSet,'actor',return_value={'status':'not_started'})as inherited:
                self.assertEqual(s.actor(tool,tool,{})['status'],'not_started')
                inherited.assert_called_once_with(tool,tool,{})
        self.assertTrue(s.unknown and s.readonly)

    def test_no_memory_configuration_no_tool_and_invalid_query_no_write(self):
        with tempfile.TemporaryDirectory()as td:
            p=Path(td);s=self.session(p)
            self.assertNotIn('query_memory',{t['function']['name']for t in s.model_tools})
            for cid,name,args in [('a','query_memory',{}),('b','read_asset',{'key':'missing'}),
                                  ('c','read_asset',{'unexpected':True})]:
                result=s.actor(cid,name,args)
                self.assertEqual(result['status'],'not_started');self.assertFalse(result['dispatched'])
            self.assertEqual(list(p.iterdir()),[])
