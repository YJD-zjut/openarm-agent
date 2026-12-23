"""Original S029 isolation and D157 raw memory, through current pure-read entry."""
import hashlib,json,tempfile,shutil
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from rua_r05.workspace import Session

root=Path('runs/82a0586f941b40f5b920596fb03d7b9a')
ledger=next(root.glob('?'*32+'.jsonl'));raw=ledger.read_bytes()
events=[json.loads(x)for x in raw.splitlines()]
assert events[-1]['kind']=='end'and events[-1]['unknown']and events[-1]['locked']
wire_raw=(root/'77.wire').read_bytes();old=json.loads(wire_raw)
assert 'read_asset'not in {t['function']['name']for t in old['tools']}
memory=Path('rua_r05/results/D157/example.jsonl');source=memory.read_bytes()
with tempfile.TemporaryDirectory()as td:
    dest=Path(td);s=object.__new__(Session)
    s.diagnostic=dict(receipt={'status':'unknown'},physical_stop='not established')
    s.unknown=s.readonly=True;s.snapshot=None;s.seen=set();s.saved={}
    s.source='offline researcher interface audit';s.arm=SimpleNamespace(run=dest)
    s.event=lambda *a,**kw:None;s.memory_path=dest/'raw-memory.jsonl'
    shutil.copyfile(memory,s.memory_path)
    names={t['function']['name']for t in s.model_tools}
    assert {'query_memory','read_asset'}<=names
    assert not names&{'move','workspace','save_asset','remember_experience'}
    with patch('socket.socket.connect',side_effect=AssertionError('network forbidden')):
        result=s.actor('raw','query_memory',{'text':'surface_point','conditions':{'body':'Panda.sim'}})
        assets=s.actor('catalogue','read_asset',{})
    assert len(result['memory']['results'])==1
    assert result['memory']['results'][0]['record']['value']['verification']=='unverified'
    assert s.memory_path.read_bytes()==source
    assert not (dest/'task-assets.jsonl').exists()
    assert s.unknown and s.readonly and s.snapshot is None
    assert raw==ledger.read_bytes()and source==memory.read_bytes()
    print(json.dumps(dict(source_run=root.name,ledger_sha256=hashlib.sha256(raw).hexdigest(),
        source_final_wire_sha256=hashlib.sha256(wire_raw).hexdigest(),
        old_offered_tools=[t['function']['name']for t in old['tools']],
        current_isolated_tools=sorted(names),memory_sha256=hashlib.sha256(source).hexdigest(),
        returned_record_key=result['memory']['results'][0]['record']['key'],
        applicability=result['memory']['results'][0]['applicability'],asset_catalogue=assets,
        isolation_preserved=True,model_generations=0,physics_steps=0,
        scope='Actual archived source plus current isolated pure-read actor only. Not a new Agent decision, '
            'physical reconciliation, knowledge correctness, autonomous recovery or behavior gain.'),indent=2))
