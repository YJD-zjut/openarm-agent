"""Monitor review of 32466a05 on actual S012 requests. No model or physics."""
from copy import deepcopy
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import sys
from .release_sequence import OUT,rows


def main():
    src=OUT.parents[1]/'R05M-sources/32466a05/simulation'
    # Pure source dependency with no client, controller or inference import.
    sys.path.insert(0,str(src))
    path=src/'rua_r05/paged_evidence.py'
    spec=importlib.util.spec_from_file_location('monitor_pinned_paged_evidence',path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    root,=(OUT.parent/'I01-R06PACKS12/R06S012').glob('?'*32)
    ledger=list(rows(next(root.glob('?'*32+'.jsonl'))))
    original=json.loads((root/'75.wire').read_bytes())
    text=original['messages'][2]['content']
    prior,_=json.JSONDecoder().raw_decode(text[text.index('['):])
    receipts={e['result']['execution']:e['result'] for e in ledger if e['kind']=='receipt' and 'physical_feedback' in e['result']}
    # Exact actual summary membership, independently tied to original receipts.
    selected=[receipts[ref['execution']] for ref in prior]
    history=[dict(role='tool',content=json.dumps(r)) for r in selected]
    seed=deepcopy(original)
    seed['messages'][2]['content']='Historical directory only. Original message indices remain available.'
    before=deepcopy((seed,history))
    out=module.append(seed,history)
    assert (seed,history)==before
    content=out['messages'][2]['content']
    added,_=json.JSONDecoder().raw_decode(content[content.index('['):])
    assert [r['execution'] for r in added]==[r['execution'] for r in prior]
    assert out['messages'][:2]==seed['messages'][:2] and out['messages'][3:]==seed['messages'][3:]
    assert out['tools']==original['tools'] and out['max_tokens']==original['max_tokens']
    for ref,receipt in zip(added,selected):
        assert ref['original_request_arguments']==receipt['physical_feedback']['request']['args']
    modes=[r['original_request_arguments'] for r in added if r['historical_boundary_only']['action']=='gripper']
    assert sum(r.get('release_continuity')=='hand_or_table' for r in modes)==2
    # Real final unknown remains unknown, no effect/start-pose fabrication.
    failed=next(e['result'] for e in reversed(ledger) if e['kind']=='receipt' and e['result'].get('status')=='unknown')
    unknown=module.append(seed,[dict(role='tool',content=json.dumps(failed))])
    data=unknown['messages'][2]['content'];one,=json.JSONDecoder().raw_decode(data[data.index('['):])[0]
    assert one['original_request_arguments']=={'command':'open','drive_steps':12}
    assert one['historical_boundary_only']=={'stop':'unknown','action':'gripper'}
    checks=['actual 22 execution membership','all original argument values','two exact hand_or_table requests',
            'source wire/history immutable','current goal and other messages unchanged','tool schema and max_tokens unchanged',
            'real unknown has no invented pose, success or default mode']
    for name,h in [('none',[]),('no physical feedback',[dict(role='tool',content='{}')])]:
        assert module.append(seed,h) is seed
        checks.append(name)
    conflicting=deepcopy(history);bad=json.loads(conflicting[0]['content']);bad['status']='different'
    conflicting.append(dict(role='tool',content=json.dumps(bad)))
    try:module.append(seed,conflicting)
    except ValueError:checks.append('conflicting duplicate rejected')
    else:raise AssertionError('conflicting duplicate')
    hashes={str(f.relative_to(src)):sha256(f.read_bytes()).hexdigest() for f in (path,src/'r03f_history_effect.py')}
    report=dict(source='32466a054f0f0dae4d943a2ecd35bc4bb01fb90d',run=root.name,wire_sha256=sha256((root/'75.wire').read_bytes()).hexdigest(),
        source_sha256=hashes,checks=checks,original_gripper_modes=modes,
        projected_original_arguments=[dict(execution=r['execution'],arguments=r['original_request_arguments']) for r in added],
        unknown=one,scope='Append-only history projection on real receipt bytes. No independent processor count or model delivery; expand capacity boundary retains existing checks and requires runtime evidence.')
    (OUT/'result.json').write_text(json.dumps(report,indent=2,allow_nan=False))
    print('verified',len(added),'actual records;',len(checks),'checks;',len(modes),'gripper arguments')


if __name__=='__main__':main()
