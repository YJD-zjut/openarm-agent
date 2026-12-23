"""Independent isolated-read and raw-experience checks; no worker or simulator."""
import ast
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def main(root):
    out=Path(os.environ['R04_OUTPUT']);sources={}
    def get(path,ref):
        raw=subprocess.check_output(['gh','api','repos/YJD-zjut/openarm-agent/contents/'+path+'?ref='+ref,
                                     '-H','Accept: application/vnd.github.raw+json'])
        sources[path]=dict(fixed=ref,sha256=hashlib.sha256(raw).hexdigest())
        (out/Path(path).name).write_bytes(raw)
        return raw
    raw=get('simulation/rua_r05/duplex.py','5cc96b01d9e7371dcf4c68b7f525d2919444826b')
    node=next(n for n in ast.parse(raw).body if isinstance(n,ast.ClassDef)and n.name=='DuplexSession')
    selected=[n for n in node.body if isinstance(n,ast.FunctionDef)and n.name in('actor','model_tools')]
    cls=ast.ClassDef(name='DuplexSession',bases=[ast.Name(id='Base',ctx=ast.Load())],keywords=[],body=selected,decorator_list=[])
    class Base:
        @property
        def model_tools(self):return [dict(function=dict(name='last_receipt'))]
        def actor(self,cid,name,args):return dict(status='base_refusal',name=name)
    def tool(name,*args):return dict(function=dict(name=name))
    ns=dict(Base=Base,tool=tool)
    exec(compile(ast.fix_missing_locations(ast.Module(body=[cls],type_ignores=[])),'fixed-duplex','exec'),ns)
    obj=ns['DuplexSession']();obj.diagnostic=dict(unknown=True);obj.unknown=obj.readonly=True
    obj.snapshot=None;obj.seen=set();obj.source='independent';record=[]
    obj.event=lambda kind,**args:record.append(dict(kind=kind,**args))
    done=concurrent.futures.Future();done.set_result(dict(status='completed',text='historical advice, not physical truth'))
    pending=concurrent.futures.Future();obj.review_jobs=dict(done=done,pending=pending)
    assert [t['function']['name']for t in obj.model_tools]==['last_receipt','read_review']
    catalog=obj.actor('catalog','read_review',{})
    result=obj.actor('done','read_review',dict(reference='done'))
    waiting=obj.actor('pending','read_review',dict(reference='pending'))
    assert catalog['reviews']==dict(done='ready',pending='pending')
    assert result['review']==done.result() and waiting['review']==dict(status='pending')
    assert obj.actor('schedule','schedule_review',dict(question='do not run'))['status']=='base_refusal'
    assert obj.actor('missing','read_review',dict(reference='missing'))['status']=='not_started'
    try:obj.actor('done','read_review',dict(reference='done'))
    except ValueError:pass
    else:raise AssertionError('duplicate accepted')
    assert obj.unknown and obj.readonly and obj.snapshot is None
    assert not hasattr(obj,'review_pool') and not hasattr(obj,'pending_review')
    raw=get('simulation/rua_r05/experience_source.py','3abd73a0a8bef25b666948d61bf33b9c81f56679')
    mod=dict(__name__='independent_experience_source');exec(compile(raw,'fixed-experience','exec'),mod)
    p=Path(root)/'raw/82a0586f941b40f5b920596fb03d7b9a'
    cid=json.loads((p/'1.response').read_bytes())['choices'][0]['message']['tool_calls'][0]['id']
    selected_files=[next(p.glob('?'*32+'.jsonl'))]+[p/f'{n}.{kind}'for n in(1,2)for kind in('wire','response')]
    before={f.name:hashlib.sha256(f.read_bytes()).hexdigest()for f in selected_files}
    value,conditions,provenance=mod['delivered'](p,1,cid)
    assert value['request']['tool']=='surface_point' and conditions==dict(body='Panda.sim',tool='surface_point')
    assert provenance['source_hashes']==before
    assert before=={f.name:hashlib.sha256(f.read_bytes()).hexdigest()for f in selected_files}
    # Investigate the documented confirmation scope, without altering originals.
    with tempfile.TemporaryDirectory()as td:
        copy=Path(td)/p.name;copy.mkdir()
        for f in selected_files:shutil.copyfile(f,copy/f.name)
        ledger=next(copy.glob('?'*32+'.jsonl'))
        events=[json.loads(s)for s in ledger.read_text().splitlines()]
        for e in events:
            if e['kind']=='delivery':e['accepted_response']=False
        ledger.write_text(''.join(json.dumps(e)+'\n'for e in events))
        altered=mod['delivered'](copy,1,cid)
        delivery_negative_accepted=altered[0]==value
        wire=copy/'2.wire';wire.write_bytes(wire.read_bytes()+b' ')
        try:mod['delivered'](copy,1,cid)
        except ValueError:wire_negative_rejected=True
        else:wire_negative_rejected=False
    assert wire_negative_rejected
    (out/'audit.json').write_text(json.dumps(dict(contributor='Monitor',sources=sources,
        isolated_review=dict(catalogue=catalog,completed=result,pending=waiting,
                             unknown_readonly_preserved=True,no_new_worker_or_schedule=True),
        original_experience=dict(content=value,conditions=conditions,provenance=provenance),
        independent_counterexample=dict(all_delivery_acceptance_false_still_extracted=delivery_negative_accepted,
            changed_preflight_wire_rejected=wire_negative_rejected,
            interpretation='Exporter currently confirms saved next-wire/preflight/call/feedback shape, '
            'not accepted_response ledger events. Raw/unverified status is appropriate; '
            'clarify or strengthen provenance before claiming accepted service delivery. '
            'This negative does not prove actual S029 failed delivery or create a learning label.'),
        model_calls=0,physics_steps=0,
        scope='Duplex actual methods AST-extracted with explicit base stub and completed/pending Future; '
        'not entire actor/MRO or actual D097 result reproduction. Experience actual delivered function '
        'on original S029 and isolated tampered copies; no Memory export/actor roundtrip, '
        'no original mutation, evaluator access, worker thread, model or physics.'),indent=2))
    print('isolated read and original raw experience checked; acceptance-provenance boundary recorded')


if __name__=='__main__':main(sys.argv[1])
