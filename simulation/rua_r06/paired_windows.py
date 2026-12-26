"""Offline: bind both orders to exact inherited prompts, trim unknown, retain first-object history."""
from pathlib import Path
import json,sys
import numpy as np
from rua_r05.exchanges import panda
from rua_r05.placement_windows import placement,partition,verify_boxes
from rua_r06.attempts import measure
from rua_r06.release_withdrawal import measure as withdrawal
from rua_r06.quarantine import audit_tail
from rua_r06.reconcile import check,lines


def bind(goals,tag=None):
    if tag=='R06S031':
        expected=[Path(__file__).with_name(name).read_text().strip()
                  for name in ('draft_task.txt','next_cube.txt')]
        check(1<=len(goals)<=2 and [g['task'] for g in goals]==expected[:len(goals)],'signal sequence')
        return [19,21][:len(goals)]
    protocol=Path(__file__).parents[1]/'rua_r05/protocol'
    table={(protocol/f'R05S{i:03}.txt').read_text().strip():b for i,b in [(3,21),(5,19)]}
    labels=[table.get(e['task']) for e in goals]
    check(1<=len(labels)<=2 and None not in labels and len(set(labels))==len(labels),'goal binding')
    return labels


def review(root):
    events=lines(next(root.glob('?'*32+'.jsonl')))
    ops=lines(root/'control/audit.jsonl')
    check(events[-1]['kind']=='end','not closed')
    cfg,=[e for e in events if e['kind']=='r05_config']
    check(cfg['scene']=='R05W','fixture')
    verify_boxes(root/'actual.xml','R05W')
    data=lines(root/'evaluation/a11.jsonl')
    unknown=None
    if events[-1]['unknown']:
        unknown=audit_tail(events,ops)['unknown']
        events=events[:next(i for i,e in enumerate(events) if e['id']==unknown)]
        k=next(i for i,x in enumerate(data) if x['key'][0]==unknown)
        check(all(x['key'][0]==unknown for x in data[k:]),'tail')
        data=data[:k]
    else:
        panda(events,ops)
    goals=[e for e in events if e['kind'] in ('current_user_task','research_followup')]
    labels=bind(goals,cfg['tag'])
    if cfg['tag']=='R06S031':
        check(json.loads((root/'re_window.json').read_bytes())['signal']=='cue','condition')
    split=events.index(goals[1]) if len(goals)==2 else len(events)
    chunks=events[:split],events[split:]
    spans=partition(data,*chunks)
    results=[]
    for i,b in enumerate(labels):
        rows=spans[i]
        check(rows[-1]['terminal'],'unconfirmed window')
        other=np.array([x['objects'][str(40-b)]['xyz'] for x in rows])
        results.append(dict(goal=goals[i]['id'],body=b,physical=placement(rows,b),
            peak_other_shift_m=float(np.max(np.linalg.norm(other-other[0],axis=1))),
            attempts=measure(events,chunks[i],rows,goals[i]['id'],b),
            withdrawal=withdrawal(chunks[i],rows)['releases']))
    return dict(run=root.name,windows=results,unknown_excluded=unknown,
                scope='Confirmed windows only, including interrupted effects. No task labels or learning authorization.')


if __name__=='__main__':
    print(json.dumps(review(Path(sys.argv[1])),indent=2,allow_nan=False))
