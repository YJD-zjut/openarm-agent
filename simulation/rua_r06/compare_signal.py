"""Verified descriptive E06 comparison. Unequal autonomous paths are not randomized effects."""
import json,sys
from pathlib import Path
from rua_r06.verify_signal import verify
from rua_r06.reconcile import check


def compare(folders):
    rows=[]
    identities=set()
    expected=dict(S003=('cue','live'),S004=('cue','serial'),S005=('other','serial'),
                  S006=('other','live'),S007=('late','live'),S008=('late','serial'))
    reference=None
    for folder in folders:
        check(folder.name.startswith('R06') and folder.name[3:] in expected,'condition')
        checked=verify(folder)
        score=json.loads((folder/'score.json').read_bytes())
        check((score['profile'],score.get('mode'))==expected[folder.name[3:]],'condition mismatch')
        refs=[r.split('  ',1)[0] for r in (folder/'originals.sha256').read_text().splitlines() if r.endswith('/actual.xml')]
        check(len(refs)==1,'xml binding')
        binding=(score['task']['task'],refs[0])
        if reference is None:reference=binding
        check(binding==reference,'different task or initial model')
        check(score['task']['id'] not in identities,'duplicate run')
        identities.add(score['task']['id'])
        rows.append(dict(condition=folder.name,profile=score['profile'],mode=score['mode'],
            requests=score['requests'],main_tokens=score['main_tokens'],review_tokens=score.get('review_tokens'),
            physical=score['physical'],terminal=score['terminal'],controls=len(score['sequence']),
            contact=checked.get('contact'),trace=checked.get('trace')))
    return dict(rows=rows,scope='Verified source and descriptive outcomes. Same task and initial XML; independent autonomous paths, not fixed-action or causal schedule comparison. No supervision verdicts.')


if __name__=='__main__':print(json.dumps(compare(list(map(Path,sys.argv[1:]))),indent=2,allow_nan=False))
