"""Recheck fixed accepted-delivery repair on originals and independent copies."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def main(root):
    root=Path(root)/'raw/82a0586f941b40f5b920596fb03d7b9a';out=Path(os.environ['R04_OUTPUT'])
    ref='e07cb11f'
    raw=subprocess.check_output(['gh','api','repos/YJD-zjut/openarm-agent/contents/simulation/rua_r05/experience_source.py?ref='+ref,
                                 '-H','Accept: application/vnd.github.raw+json'])
    ns={'__name__':'fixed_source_review'};exec(compile(raw,'fixed-experience-source','exec'),ns)
    cid=json.loads((root/'1.response').read_bytes())['choices'][0]['message']['tool_calls'][0]['id']
    files=[next(root.glob('?'*32+'.jsonl'))]+[root/f'{n}.{k}'for n in(1,2)for k in('wire','response')]
    before={p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in files}
    original=ns['delivered'](root,1,cid)
    controls=[]
    with tempfile.TemporaryDirectory()as td:
        p=Path(td)/root.name;p.mkdir()
        for f in files:shutil.copyfile(f,p/f.name)
        ledger=next(p.glob('?'*32+'.jsonl'));events=[json.loads(s)for s in ledger.read_text().splitlines()]
        for turn in (1,2):
            lo=next(i for i,e in enumerate(events)if e['kind']=='preflight'and e['turn']==turn)
            hi=next((i for i in range(lo+1,len(events))if events[i]['kind']=='preflight'),len(events))
            indices=[i for i in range(lo+1,hi)if events[i]['kind']=='delivery'and events[i]['wire']==events[lo]['wire']]
            assert len(indices)==1;index=indices[0]
            for label in ('false','non_boolean','missing','wrong_wire','duplicate','late'):
                changed=json.loads(json.dumps(events));entry=changed[index]
                if label=='false':entry['accepted_response']=False
                elif label=='non_boolean':entry['accepted_response']=1
                elif label=='wrong_wire':entry['wire']='0'*64
                elif label=='missing':changed.pop(index)
                elif label=='duplicate':changed.insert(index+1,dict(entry))
                else:
                    late=changed.pop(index);changed.insert(hi,late)
                ledger.write_text(''.join(json.dumps(e)+'\n'for e in changed))
                try:ns['delivered'](p,1,cid)
                except ValueError:controls.append(dict(turn=turn,negative=label,rejected=True))
                else:raise AssertionError((turn,label))
        # Unrelated accepted delivery in the interval should not invalidate
        # the one exactly bound to this wire: avoid over-restricting sources.
        changed=json.loads(json.dumps(events));i=next(i for i,e in enumerate(changed)if e['kind']=='delivery')
        unrelated=dict(changed[i],wire='f'*64);changed.insert(i+1,unrelated)
        ledger.write_text(''.join(json.dumps(e)+'\n'for e in changed))
        assert ns['delivered'](p,1,cid)[:2]==original[:2]
    assert before=={p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in files}
    (out/'audit.json').write_text(json.dumps(dict(contributor='Monitor',fixed=ref,
        source_sha256=hashlib.sha256(raw).hexdigest(),original_content_and_conditions=original[:2],
        original_provenance=original[2],negative_controls=controls,
        unrelated_different_wire_receipt_does_not_reject=True,originals_unchanged=True,
        model_calls=0,physics_steps=0,
        scope='Actual repaired delivered function with original S029 five files and independent mutations. '
              'Two rounds individually checked; twelve negatives and unrelated positive. No Memory export, '
              'new Agent run, evaluator use, authenticated-log provenance, physical/learning benefit '
              'or automatic online permission change. Original counterexample retained at old fixed version.'),indent=2))
    print('D159 original positive and twelve independent accepted-delivery negatives pass')


if __name__=='__main__':main(sys.argv[1])
