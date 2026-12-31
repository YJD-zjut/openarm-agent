"""Offline only. Link a prediction to what was sent and what actually moved.

A later message may contain an old estimate. Identical coordinates or similar
fingers elsewhere in the episode cannot bind a result to that estimate.
"""
import json
import sys
from pathlib import Path
from .episode_check import check, digest, lines, run_dir, unique


def sealed(root, folder):
    entries = [s.split('  ', 1) for s in (folder/'originals.sha256').read_text().splitlines()]
    hashes = {name:h for h,name in entries}
    check(len(entries)==len(hashes), 'duplicate original')
    def verified(name):
        path = root / name
        check(digest(path)==hashes[str(path.relative_to('runs'))], name)
        return path
    return verified


def exposure(call_id, view, messages):
    """Require direct full payload on the wire. Never infer use from an event."""
    found = [m for m in messages if m.get('role')=='tool' and m.get('tool_call_id')==call_id]
    if not found:
        return False
    check(len(found)==1, 'ambiguous receipt')
    try:
        payload = json.loads(found[0]['content'])
    except (TypeError, ValueError):
        return False
    if not isinstance(payload,dict) or 'unloaded_direct_osc' not in payload:
        return False
    check(all(k in payload and payload[k]==view[k] for k in
              ('ref','snapshot','state','prediction','unloaded_direct_osc')), 'changed prediction')
    return True


def review(tag):
    root=run_dir(tag)
    file=sealed(root, Path('rua_r08f')/tag[1:])
    events=lines(file(next(root.glob('?'*32+'.jsonl')).name))
    check(events[-1]['kind']=='end','unfinished')
    by_id=unique(events,'id')
    receipts=unique([e for e in events if e['kind']=='receipt'],'call_id')
    deliveries=unique([e for e in events if e['kind']=='delivery'],'wire')
    plans=unique([e['record'] for e in events if e['kind']=='workspace_plan'],'ref')
    moves=unique([e for e in events if e['kind']=='goal_resolution'],'cid')
    ops=lines(file('evaluation/boundary.jsonl'))
    control=lines(file('control/audit.jsonl'))
    check([op['receipt'] for op in ops]==[c['receipt'] for c in control], 'boundary receipts')
    worker={o['receipt']['execution']:o for o in ops}
    check(len(ops)==len(worker), 'duplicate execution')
    samples={}
    with file('evaluation/a11.jsonl').open() as trace:
        for item in map(json.loads,trace):
            key=item['key'][0]
            if key=='init':continue
            op=worker[key]
            count=samples.setdefault(key,dict(count=0,terminal=False,fingers=0,first=None))
            i=count['count']
            check(not count['terminal'] and abs(item['time']-.05*op['start']-.002*i)<1e-8, 'worker clock')
            count.update(count=i+1,terminal=item['terminal'])
            if item['fingers']:
                count['fingers']+=1
                if not count['first']:
                    count['first']=dict(index=item['index'],fingers=item['fingers'])
    estimates={}
    written=[]
    turn=0
    state=snapshot=None
    for event in events:
        kind=event['kind']
        if kind=='sample':
            state=event['state']['id']
            snapshot=event['snapshot_id']
        elif kind=='receipt':
            result=event['result']
            if result.get('body'):
                state=result['body'].get('id')
        elif kind=='osc_estimate':
            ref=event['ref']
            plan=plans[ref]
            view=receipts[event['cid']]['result']
            check(ref not in estimates and all(plan[k]==view[k]==event[k] for k in
                  ('state','snapshot','ref')) and view['prediction']==plan['prediction'] and
                  event['state']==state and event['snapshot']==snapshot and
                  view['unloaded_direct_osc']==event['public'], 'forecast source')
            check(len(event['hits'])==event['public']['intervals_with_overlap'], 'hit count')
            estimates[ref]=dict(call=event['cid'],turn=turn,snapshot=snapshot,state=state,
                intervals=len(event['hits']), seconds=event['seconds'],
                scratch=event['scratch_integrations'],goal=plan['prediction']['target'],
                planned_gaps_mm=[r[4:] for r in view.get('visible_pad_intervals',{}).get('rows',[])],
                same_capture=[],later_context=[])
        elif kind=='preflight':
            turn=event['turn']
            path=file(f'{turn}.wire')
            check(digest(path)==event['wire'], 'wire')
            delivery=deliveries[event['wire']]
            if not delivery['accepted_response']:
                continue
            messages=json.loads(path.read_bytes())['messages']
            for item in estimates.values():
                cid=item['call']
                if exposure(cid, receipts[cid]['result'],messages):
                    check(cid in delivery['receipt_ids'],'receipt availability')
                    fresh=state==item['state'] and snapshot==item['snapshot']
                    item['same_capture' if fresh else 'later_context'].append(turn)
        elif kind=='dispatch':
            eid=event['execution']
            decision=by_id[by_id[eid]['decision']]['intent']
            call=decision['call_id']
            op=worker[eid]
            check(op['cmd']==event['cmd'], 'worker command')
            n=samples[eid]
            check(n['terminal'] and n['count']==25*(op['end']-op['start'])+1,'worker coverage')
            link=moves.get(call,{})
            ref=link.get('ref')
            estimate=estimates.get(ref)
            direct=bool(estimate and link['mode']=='OSC goal only' and
                link['resolved']==event['cmd']==estimate['goal'] and
                decision['state_id']==estimate['state'] and snapshot==estimate['snapshot'])
            written.append(dict(turn=turn,execution=eid,action=op['action'],cmd=op['cmd'],
                status=op['receipt']['status'],ref=ref,
                matched_estimate=direct, in_model_request=bool(direct and turn in estimate['same_capture']),
                worker=n))
            # After a dispatch, even if the geometry looks the same, that
            # capture cannot certify a subsequent action.
            state=None
    return dict(run=root.name,unknown=events[-1]['unknown'],estimates=estimates,commands=written,
        missing=sum(e['kind']=='osc_estimate_missing' for e in events),
        scope='Current snapshot and state, exact target, direct OSC only. Availability does not prove reliance. Offline finger samples include terminal. Protection and unknown unchanged.')


if __name__=='__main__':
    print(json.dumps(review(sys.argv[1]),indent=1,allow_nan=False))
