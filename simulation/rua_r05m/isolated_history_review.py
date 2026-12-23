"""Actual D158 read methods with real stores and an explicit refusal-only base."""
import ast
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import types


def main():
    ref='2dc341d5b5bd065d56a54e405fc2df36974b8c17'
    out=Path(os.environ['R04_OUTPUT']);sources={}
    def get(path):
        raw=subprocess.check_output(['gh','api','repos/YJD-zjut/openarm-agent/contents/'+path+'?ref='+ref,
                                     '-H','Accept: application/vnd.github.raw+json'])
        sources[path]=hashlib.sha256(raw).hexdigest()
        return raw
    pkg=types.ModuleType('rua_r05');pkg.__path__=[];sys.modules['rua_r05']=pkg
    mods={}
    for name in ('assets','memory','asset_access','archive_prompt'):
        raw=get('simulation/rua_r05/'+name+'.py')
        mod=types.ModuleType('rua_r05.'+name);sys.modules[mod.__name__]=mod
        exec(compile(raw,'fixed-'+name,'exec'),mod.__dict__);mods[name]=mod
    raw=get('simulation/rua_r05/workspace.py')
    original=next(n for n in ast.parse(raw).body if isinstance(n,ast.ClassDef)and n.name=='Session')
    methods=[n for n in original.body if isinstance(n,ast.FunctionDef)and n.name in ('model_tools','actor')]
    cls=ast.ClassDef(name='Session',bases=[ast.Name(id='Base',ctx=ast.Load())],keywords=[],body=methods,decorator_list=[])
    def tool(name,*args):return dict(function=dict(name=name))
    refused=[]
    class Base:
        @property
        def model_tools(self):return [tool('past_view'),tool('last_receipt')]
        def actor(self,cid,name,args):
            refused.append(name)
            return dict(status='not_started',dispatched=False,reason='explicit base isolation stub')
    ns=dict(Base=Base,tool=tool,Assets=mods['assets'].Assets,Memory=mods['memory'].Memory,
            read_assets=mods['asset_access'].read,with_source=mods['asset_access'].with_source)
    exec(compile(ast.fix_missing_locations(ast.Module(body=[cls],type_ignores=[])),'fixed-workspace-methods','exec'),ns)
    with tempfile.TemporaryDirectory()as td:
        folder=Path(td)/'independent-run';folder.mkdir()
        memory=mods['memory'].Memory(Path(td)/'memory.jsonl')
        row=memory.record(dict(original_feedback='unverified historical example'),
                          dict(body='OpenArm.native.sim'),dict(source='independent fixture, not task truth'))
        assets=mods['assets'].Assets(folder/'task-assets.jsonl')
        assets.put('same',dict(stored='unverified task asset'),dict(source='independent fixture'))
        obj=ns['Session']();obj.diagnostic={'unknown':'original'};obj.unknown=obj.readonly=True
        obj.snapshot=None;obj.seen=set();obj.source='independent';obj.arm=types.SimpleNamespace(run=folder)
        obj.memory_path=memory.store.path;obj.assets=assets;obj.saved={'same':{'different':'workspace value'}}
        obj.event=lambda *a,**kw:None
        original_bytes={str(p):p.read_bytes()for p in (memory.store.path,assets.path)}
        offered={t['function']['name']for t in obj.model_tools}
        assert offered=={'past_view','last_receipt','read_asset','query_memory'}
        read=obj.actor('read','read_asset',dict(key='same'))
        assert read['status']=='read' and read['asset']['same_key_in_both_stores']
        queried=obj.actor('query','query_memory',dict(conditions=dict(body='OpenArm.native.sim',payload='holding')))
        match,=queried['memory']['results'];assert match['record']==row
        assert match['condition_comparison']['payload']=='unknown'
        assert match['learning_eligibility']=='not established'
        for name in ('save_asset','remember_experience','workspace','move','gripper','observe'):
            assert obj.actor('reject-'+name,name,{})['status']=='not_started'
        assert len(refused)==6
        try:obj.actor('query','query_memory',{})
        except ValueError:pass
        else:raise AssertionError('duplicate accepted')
        obj.memory_path=None
        assert 'query_memory' not in {t['function']['name']for t in obj.model_tools}
        assert obj.actor('no-memory','query_memory',{})['status']=='not_started'
        assert obj.unknown and obj.readonly and obj.snapshot is None
        assert original_bytes=={p:Path(p).read_bytes()for p in original_bytes}
        # Verify generated archival hints don't advertise recall after adding
        # history tools; this is a prompt-only projection, not permission.
        a=mods['archive_prompt'];wire=dict(tools=[tool(n)for n in offered],messages=[
            dict(role='system',content='base'+a.DUAL+'[]'),dict(role='user',content='task'),
            dict(role='user',content=a.REFS+a.READ+'[]')])
        projected=a.project(wire)
        assert 'recall(' not in projected['messages'][0]['content']
        assert a.READ not in projected['messages'][2]['content']
        assert 'recall(' in wire['messages'][0]['content']
        data=dict(contributor='Monitor',fixed=ref,source_sha256=sources,
                  actual_offered_tools=sorted(offered),historical_read=read,
                  memory_query=queried,write_and_body_routes_delegate_to_base=refused,
                  unknown_readonly_snapshot_preserved=True,store_files_unchanged=True,
                  unsupported_recall_hint_removed_without_input_mutation=True,
                  model_calls=0,physics_steps=0,
                  scope='Actual shared Session.model_tools/actor AST methods, original Assets/Memory/access/prompt '
                  'functions with explicit base refusal stub and independent store fixture. Not full shared MRO '
                  'or actual S029 isolation replay; no evidence that base guard is independently exercised here. '
                  'Local historical reads and no store mutation verified, no new capture/reconciliation, '
                  'model use, physical recovery, learning benefit or production adoption.')
        (out/'audit.json').write_text(json.dumps(data,indent=2))
    print('D158 actual historical reads with real stores work; delegation/unknown/prompt boundaries preserved')


if __name__=='__main__':main()
