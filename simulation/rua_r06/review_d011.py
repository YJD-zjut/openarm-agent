"""Cross-check portable packets. No replay or promotion of unknown releases."""
from pathlib import Path
import json
from rua_r06.review_d006 import load,compare,check,audit_tail,inspect


def contrast(directory):
    paths=[directory/name for name in ('R06S020','R06D009','R06D010','R06D011')]
    runs=[load(p) for p in paths]
    original=runs[0][1][-1]['cmd']
    check(original==dict(grip=-1,drive_steps=12,release_continuity='hand_or_table'),'original')
    for (events,ops,rows),extra in zip(runs[:3],({},dict(stabilize_release=True),dict(release_control='zero_increment'))):
        check(audit_tail(events,ops)['prefix_count']==7 and ops[-1]['cmd']==dict(original,**extra),'variant')
        check([x['cmd'] for x in ops[:-1]]==[x['cmd'] for x in runs[0][1][:-1]],'prefix')
        prefix=lambda r:[{k:x[k] for k in ('time','objects','tcp','fingers','pairs','ctrl')} for x in r if x['action']!='release']
        check(prefix(rows)==prefix(runs[0][2]),'changed prefix')
    result=compare(*runs[2:],body=21,prefix=7)
    result['edges']=[inspect(p) for p in paths]
    return result


if __name__=='__main__':
    print(json.dumps(contrast(Path('rua_r06/results')),indent=2,allow_nan=False))
