"""Original native exchange plus existing shared raw Memory, no inference/physics."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import types

from rua_r05m.native_experience_source import delivered


def main(root,journal,run_tag):
    root,journal=Path(root),Path(journal)
    out=Path(os.environ['R04_OUTPUT'])
    call=json.loads((root/'0.response.json').read_bytes())['choices'][0]['message']['tool_calls'][0]
    cid=call['id']
    names=['events.json']+[f'{t}.{k}.json'for t in(0,1)for k in('request','response')]
    source_before={n:hashlib.sha256((root/n).read_bytes()).hexdigest()for n in names}
    content,conditions,provenance=delivered(root,0,cid,journal,run_tag)
    assert content['request']['tool']=='get_robot_snapshot'
    assert conditions==dict(body='OpenArm.native.sim',tool='get_robot_snapshot')
    # Reuse the actual shared implementation, no copied replacement store.
    fixed='3abd73a0a8bef25b666948d61bf33b9c81f56679';sources={}
    package=types.ModuleType('rua_r05');package.__path__=[];sys.modules['rua_r05']=package
    for name in ('assets','memory'):
        raw=subprocess.check_output(['gh','api','repos/YJD-zjut/openarm-agent/contents/simulation/rua_r05/'+name+'.py?ref='+fixed,
                                     '-H','Accept: application/vnd.github.raw+json'])
        sources[name]=hashlib.sha256(raw).hexdigest()
        mod=types.ModuleType('rua_r05.'+name);sys.modules[mod.__name__]=mod
        exec(compile(raw,'fixed-shared-'+name,'exec'),mod.__dict__)
    memory=sys.modules['rua_r05.memory'].Memory(out/'raw-memory.jsonl')
    record=memory.record(content,conditions,provenance)
    query=memory.query(conditions=dict(body='OpenArm.native.sim',tool='get_robot_snapshot',payload='holding'))
    result,=query['results']
    assert result['record']==record
    assert result['condition_comparison']['payload']=='unknown'
    assert result['learning_eligibility']=='not established'
    assert record['value']['kind']=='raw experience' and record['value']['verification']=='unverified'
    negatives=[]
    with tempfile.TemporaryDirectory()as td:
        copy=Path(td)/root.name;copy.mkdir();j=Path(td)/'journal';j.mkdir()
        for n in names:shutil.copyfile(root/n,copy/n)
        for n in provenance['journal_hashes']:shutil.copyfile(journal/n,j/n)
        first_rid=json.loads((copy/'0.response.json').read_bytes())['client_request_id']
        jp=j/(first_rid+'.jsonl');original=jp.read_bytes()
        def reject(label):
            try:delivered(copy,0,cid,j,run_tag)
            except (ValueError,KeyError,TypeError):negatives.append(label)
            else:raise AssertionError('negative accepted: '+label)
        rows=[json.loads(s)for s in original.splitlines()]
        for label,changed in (
            ('missing_acceptance',[r for r in rows if r['event']!='accepted']),
            ('wrong_accepted_run',[dict(r,identity=dict(r['identity'],run_id='wrong'))if r['event']=='accepted'else r for r in rows]),
            ('wrong_response_digest',[dict(r,response_fingerprint='0'*64)if r['event']=='transport_response'else r for r in rows]),
            ('duplicate_acceptance',rows+[next(r for r in rows if r['event']=='accepted')])):
            jp.write_text(''.join(json.dumps(r)+'\n'for r in changed));reject(label)
        jp.write_bytes(original)
        p=copy/'1.response.json';saved=p.read_bytes();p.write_text(json.dumps(dict(delivery='unknown',error='delivery_unknown')))
        reject('next_response_unknown');p.write_bytes(saved)
        p=copy/'events.json';saved=p.read_bytes();e=json.loads(saved)
        next(c for c in e['calls']if c['i']==0 and c['id']==cid)['result']={'wrong':'feedback'}
        p.write_text(json.dumps(e));reject('event_feedback_mismatch');p.write_bytes(saved)
        for turn in (0,1):
            p=copy/f'{turn}.request.json';saved=p.read_bytes();wire=json.loads(saved)
            wire['messages'].append(dict(role='user',content='independent substituted message'))
            p.write_text(json.dumps(wire));reject('submitted_messages_changed_'+str(turn));p.write_bytes(saved)
    assert source_before=={n:hashlib.sha256((root/n).read_bytes()).hexdigest()for n in names}
    (out/'audit.json').write_text(json.dumps(dict(contributor='Monitor',shared_memory_fixed=fixed,
        shared_memory_source_sha256=sources,source_run=root.name,provenance=provenance,
        raw_memory_record=record,query=result,negative_controls_rejected=negatives,
        original_files_unchanged=True,model_calls=0,physics_steps=0,
        scope='Native A15 original first exchange; real existing Memory.record/query on new journal. '
              'No online default, Session.actor, Agent autonomous memory choice, evaluator truth, '
              'physics/learning benefit, production adoption or authenticated source certification. '
              'Negative controls on independent minimal copies; count/names above are authoritative. '
              'Originals and old scores untouched.'),indent=2))
    print('native exchange entered existing raw Memory; eight provenance negatives rejected, originals unchanged')


if __name__=='__main__':main(*sys.argv[1:])
