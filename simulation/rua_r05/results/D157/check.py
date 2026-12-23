"""Source -> existing Memory -> real query handler, no new model/body."""
import json,tempfile,hashlib
from pathlib import Path
from types import SimpleNamespace
from rua_r05.experience_source import export
from rua_r05.workspace import Session
root=Path('runs/82a0586f941b40f5b920596fb03d7b9a')
# Original first metric read, before a physical action or task outcome.
response=json.loads((root/'1.response').read_bytes());call=response['choices'][0]['message']['tool_calls'][0]
source_names=['1.wire','1.response','2.wire','2.response',next(root.glob('?'*32+'.jsonl')).name]
before={name:hashlib.sha256((root/name).read_bytes()).hexdigest()for name in source_names}
with tempfile.TemporaryDirectory()as td:
 base=Path(td);out=base/'new-raw-memory.jsonl';row=export(root,1,call['id'],out)
 s=object.__new__(Session);s.diagnostic=None;s.unknown=False;s.seen=set();s.source='offline developer retrieval'
 s.snapshot=None;s.arm=SimpleNamespace(run=base);s.memory_path=out;s.event=lambda *a,**kw:None
 r=s.actor('query','query_memory',dict(text='surface_point',conditions={'body':'Panda.sim','tool':'surface_point','payload':'unknown'}))
 assert r['status']=='read'and len(r['memory']['results'])==1
 found=r['memory']['results'][0];assert found['record']==row
 assert found['condition_comparison']==dict(body='equal',tool='equal',payload='unknown')
 assert found['applicability']==found['learning_eligibility']=='not established'
 assert not hasattr(s.arm,'frame')and s.snapshot is None and not s.unknown
 # Round trip has no answer/physics outcome tag; unknowns remain in original feedback.
 assert row['value']['verification']=='unverified'
 assert all(hashlib.sha256((root/name).read_bytes()).hexdigest()==h for name,h in before.items())
 Path(__file__).with_name('example.jsonl').write_bytes(out.read_bytes())
 report=dict(source_run=root.name,source_turn=1,call_id=call['id'],
   conditions=row['value']['conditions'],feedback_status=row['value']['content']['feedback'].get('status'),
   provenance=row['provenance'],raw_record_sha256=hashlib.sha256(out.read_bytes()).hexdigest(),
   returned_condition_comparison=found['condition_comparison'],applicability=found['applicability'],
   selection='researcher selected original first native metric exchange, not a success/example label',
   retrieval='current actual Session.actor query_memory; not a model-selected query or online deployment',
   original_run_unchanged=True,model_generations=0,physics_steps=0,
   scope='Explicit copy/retrieval plumbing only; no learned knowledge, semantic correctness, decision change or task gain.')
 print(json.dumps(report,indent=2))
