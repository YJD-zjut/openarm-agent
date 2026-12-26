"""Offline S022 matched forks. Run from simulation/ with python -m rua_r06.review_box_release."""
import json
import math
from pathlib import Path

from r01_a11_guard import SIDE
from rua_r06.review_d006 import audit_tail, check, load, panda


def facts(row):
    return {k: row[k] for k in ('time','index','terminal','objects','tcp','fingers',
                                 'pairs','ctrl','pads','basis','action')}


def review(folder):
    events, original, frames = load(folder/'R06S022')
    check(audit_tail(events, original)['prefix_count']==9, 'unknown tail')
    cmd = original[-1]['cmd']
    check(cmd == dict(grip=-1,drive_steps=15,release_continuity='hand_or_table'), 'source')
    first = next(i for i,x in enumerate(frames) if x['key'][0]==original[-1]['receipt']['execution'])
    prefix = list(map(facts, frames[:first]))
    check(prefix[-1]['action']=='carry' and prefix[-1]['terminal'], 'prefix endpoint')
    result = dict(shared_prefix_samples=len(prefix))
    paired = []
    for tag, mode in [('R06S022',None),('R06D012','hand_or_table'),('R06D013','supported_open')]:
        e, ops, rows = load(folder/tag)
        if mode:
            check(len(panda(e,ops))==11 and ops[-1]['action']=='move','confirmed chain')
            check([a['cmd'] for a in ops[:-2]]==[a['cmd'] for a in original[:-1]], 'prefix commands')
            check(list(map(facts,rows[:len(prefix)]))==prefix,'prefix samples')
            paired.append(list(map(facts,rows)))
        release=ops[-2 if mode else -1]
        check(release['action']=='release' and release['start']==129,'target release')
        if mode:
            check(release['cmd']==dict(cmd,release_control='zero_increment',release_continuity=mode),'variant')
        window=[x for x in rows if x['key']==[release['receipt']['execution'],release['revision']]]
        check(window==rows[len(prefix):len(prefix)+len(window)] and window[-1]['terminal'],'boundary')
        check(len(window)==len(release['samples']) and all(
            x['index']==a[:2] and x['time']==a[2] and x['fingers']==a[3]
            for x,a in zip(window,release['samples'])), 'worker coverage')
        check({b for x in window for _,b,_ in x['fingers']}=={19},'body')
        def obj(x):
            return x['objects']['19']
        gaps=[x for x in window if 1 not in obj(x)['links']]
        out=dict(steps=ops[-1]['end'],receipt=release['receipt'],samples=len(window),
                 no_table_samples=len(gaps),no_table_and_not_bilateral=[
                     x['index'] for x in gaps if len({SIDE[g] for g,b,ok in x['fingers'] if ok})!=2],
                 max_clearance_mm=max(obj(x)['clearance'] for x in window)*1000)
        if mode:
            tail=rows[len(prefix)+len(window)-1:]
            check(all(1 in obj(x)['links'] and x['fingers']==[] and not x['error']
                      for x in tail),'withdrawal evidence')
            out.update(withdrawal_window_s=tail[-1]['time']-tail[0]['time'],
                       max_drift_mm=1000*max(math.dist(obj(x)['xyz'],obj(tail[0])['xyz']) for x in tail),
                       tcp_distance_mm=1000*math.dist(tail[0]['tcp'],tail[-1]['tcp']))
        result[tag]=out
    result['identical_D012_D013_physical_fields']=paired[0]==paired[1]
    return result


if __name__=='__main__':
    print(json.dumps(review(Path('rua_r06/results')),indent=2,allow_nan=False))
