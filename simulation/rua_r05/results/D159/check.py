"""Original source acceptance and Monitor's counterexample, without new inference."""
import hashlib,json,shutil,tempfile
from pathlib import Path
from rua_r05.experience_source import delivered,export

root=Path('runs/82a0586f941b40f5b920596fb03d7b9a')
ledger=next(root.glob('?'*32+'.jsonl'))
files=[ledger.name,'1.wire','1.response','2.wire','2.response']
before={name:hashlib.sha256((root/name).read_bytes()).hexdigest()for name in files}
call=json.loads((root/'1.response').read_bytes())['choices'][0]['message']['tool_calls'][0]['id']
value,conditions,provenance=delivered(root,1,call)
with tempfile.TemporaryDirectory()as td:
    base=Path(td);copy=base/'source';copy.mkdir()
    for name in files:shutil.copyfile(root/name,copy/name)
    events=[json.loads(x)for x in (copy/ledger.name).read_bytes().splitlines()]
    original_acceptances=[e for e in events if e['kind']=='delivery']
    assert len(original_acceptances)==77 and all(e['accepted_response']is True for e in original_acceptances)
    for e in events:
        if e['kind']=='delivery':e['accepted_response']=False
    (copy/ledger.name).write_text(''.join(json.dumps(e)+'\n'for e in events))
    output=base/'must-not-exist'
    try:export(copy,1,call,output)
    except ValueError as exc:rejected=str(exc)
    else:raise AssertionError('Monitor negative not rejected')
    assert not output.exists()
    assert all(hashlib.sha256((root/name).read_bytes()).hexdigest()==digest for name,digest in before.items())
    print(json.dumps(dict(contributor='Scientist',independent_counterexample_source='Monitor I01-D156157CHECK1',
        actual_source_run=root.name,source_hashes=before,original_acceptance_count=len(original_acceptances),
        original_acceptance_all_true=True,provenance=provenance,
        conditions=conditions,feedback_status=value['feedback']['status'],
        all_acceptances_false_rejected=rejected,no_output_created=True,original_unchanged=True,
        model_generations=0,physics_steps=0,
        scope='Runtime accepted-response records bound to each original preflight interval and wire SHA. '
              'Acceptance is not physical correctness, understanding, applicability or learning qualification.'),indent=2))
