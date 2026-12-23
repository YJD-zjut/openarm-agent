"""Offline A15 check. Pass management clone and optionally original receipt directory."""
import io, json, subprocess, sys, tarfile, tempfile
from pathlib import Path
from hashlib import sha256
from types import SimpleNamespace
from rua_r05.memory import Memory
from rua_r05.workspace import Session
from rua_r05m.native_experience_source import delivered
from rua_r05m.session_binding import fingerprint

def source(name):
    return subprocess.check_output(['git','-C',sys.argv[1],'show','667e594:research/r05_monitor/'+name])

row=json.loads(source('M02-NATIVEEXP01/raw-memory.jsonl'))
p=row['provenance']
real=len(sys.argv)==3
with tempfile.TemporaryDirectory() as tmp:
    base=Path(tmp)
    root=base/p['run']
    root.mkdir()
    journal=Path(sys.argv[2]) if real else base
    with tarfile.open(fileobj=io.BytesIO(source('M05-A15/originals.tar.xz')), mode='r:xz') as tar:
        for name,digest in p['source_hashes'].items():
            raw=tar.extractfile(f'runs/{root.name}/{name}').read()
            assert sha256(raw).hexdigest()==digest
            (root/name).write_bytes(raw)
    if real:
        for name,digest in p['journal_hashes'].items():
            assert sha256((journal/name).read_bytes()).hexdigest()==digest
    else:
        for i in (0,1):
            wire=json.loads((root/f'{i}.request.json').read_bytes())
            packet=json.loads((root/f'{i}.response.json').read_bytes())
            packet.pop('delivery')
            rid=packet['client_request_id']
            endpoint=dict(worker_pid=123,service_id='synthetic',gpu='synthetic',model_revision=packet['revision'])
            ident=dict(endpoint,request_id=rid,run_id=p['run_tag'],bridge_id=packet['bridge_request_id'])
            records=[dict(event='post_intent',endpoint=endpoint,run_id=p['run_tag'],
                          payload_fingerprint=fingerprint(dict(wire,client_request_id=rid))),
                     dict(event='accepted',identity=ident),
                     dict(event='sample',worker_event=dict(identity=ident,phase='completed',partial=False,
                                                          generated_tokens=len(packet['token_ids']))),
                     dict(event='transport_response',response_fingerprint=fingerprint(packet))]
            (base/(rid+'.jsonl')).write_text(''.join(json.dumps(dict(r,request_id=rid))+'\n' for r in records))
    def read():
        return delivered(root,p['turn'],p['call_id'],journal,p['run_tag'])
    content,conditions,prov=read()
    assert content==row['value']['content'] and conditions==row['value']['conditions']
    assert all(prov[k]==p[k] for k in ('source_hashes','requested_model','native_model'))
    rejected=[]
    for i in (0,1):
        f=root/f'{i}.request.json'
        saved=f.read_bytes()
        change=json.loads(saved)
        change['messages'].insert(0,dict(role='system',content='changed'))
        f.write_text(json.dumps(change))
        try:
            read()
        except ValueError as err:
            assert str(err)=='native request fingerprint mismatch'
            rejected.append(f.name)
        else:
            raise AssertionError('altered request passed')
        finally:
            f.write_bytes(saved)
    if real:
        published=json.loads(subprocess.check_output(['git','-C',sys.argv[1],'show',
            '1861482:research/r05_monitor/M02-NATIVEEXP02/raw-memory.jsonl']))
        assert prov==published['provenance'] and published['value']==row['value']
        p=prov
    # Query the original published row, never persist synthetic provenance.
    s=object.__new__(Session)
    s.diagnostic=None
    s.unknown=False
    s.seen=set()
    s.source='offline developer retrieval'
    s.snapshot=None
    s.arm=SimpleNamespace(run=base)
    s.memory_path=base/'memory.jsonl'
    s.event=lambda *a,**kw:None
    recorded=Memory(s.memory_path).record(content,conditions,p)
    assert recorded['value']==row['value']
    results={}
    for body in ('OpenArm.native.sim','Panda.sim'):
        reply=s.actor(body,'query_memory',dict(text=conditions['tool'],conditions=dict(conditions,body=body,payload='unknown')))
        found,=reply['memory']['results']
        assert found['record']==recorded and found['applicability']==found['learning_eligibility']=='not established'
        results[body]=found['condition_comparison']
        assert results[body]==dict(body='equal' if body==conditions['body'] else 'different',tool='equal',payload='unknown')
    print(json.dumps(dict(source=p['run'],original_sha_checks=len(p['source_hashes']),
        receipts='original' if real else 'synthetic only',changed_inputs_rejected=rejected,
        published_value_match=True,exp02_provenance_match=True if real else None,query=results,learning='not established',physics=0,generations=0),indent=2))
