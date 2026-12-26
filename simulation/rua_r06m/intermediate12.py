"""Independent S012 time windows and model input provenance. No physics or inference."""
from collections import Counter
from hashlib import sha256
import json
from .release_sequence import OUT,rows,geom,sides,table,delta
from .serial_audit import metrics


def main(n=12):
    assert n in (12,13)
    root,=(OUT.parent/f'I01-R06PACKS{n}/R06S{n:03d}').glob('?'*32)
    log_path,=root.glob('?'*32+'.jsonl')
    log=list(rows(log_path))
    ops=list(rows(root/'control/audit.jsonl'))[1:]
    samples=[r for r in rows(root/'evaluation/a11.jsonl') if r['key'][0]!='init']
    by_id={o['receipt']['execution']:[r for r in samples if r['key'][0]==o['receipt']['execution']] for o in ops}
    join,=[e for e in log if e['kind']=='research_followup']
    split=sum(e['kind']=='dispatch' for e in log[:log.index(join)])
    assert (split,len(ops))==((9,32) if n==12 else (7,14))
    known=ops[:-1]
    assert all(x['receipt']['status']=='segment_finished' for x in known)
    assert ops[-1]['receipt']['status']=='unknown'
    windows=[]
    starts=[i for i,o in enumerate(ops) if o['action']=='close']
    for index,i in enumerate(starts):
        finish=min(starts[index+1] if index+1<len(starts) else len(ops),split if i<split else len(ops))
        object_id=19 if i<split else 21
        selected=ops[i:finish]
        # Unknown backend samples have no trustworthy completed receipt. Keep separate.
        prefix=[o for o in selected if o['receipt']['status']=='segment_finished']
        physical=[r for o in prefix for r in by_id[o['receipt']['execution']]]
        z0=geom(physical[0],object_id)['xyz'][2]
        holding=[r for r in physical if len(sides(r,object_id))==2 and not geom(r,object_id)['links']]
        result=metrics(physical,object_id)
        releases=[]
        for o in prefix:
            if o['action']!='release':continue
            anchor=by_id[o['receipt']['execution']][-1]
            after=[r for r in physical if r['time']>=anchor['time']]
            positions=[sum((v-w)**2 for v,w in zip(r['tcp'],anchor['tcp']))**.5 for r in after]
            peak=after[max(range(len(after)),key=positions.__getitem__)]
            # First contiguous settled/no-finger window after this actual terminal.
            free=[r for r in after if table(r,object_id) and not sides(r,object_id)]
            first=free[0] if free else None
            settled=[]
            if first:
                for r in after[after.index(first):]:
                    if not table(r,object_id) or sides(r,object_id):break
                    settled.append(r)
            releases.append(dict(execution=o['receipt']['execution'],command=o['cmd'],release_time=anchor['time'],
                maximum_observed_tcp_from_release_mm=max(positions)*1000,peak_time=peak['time'],
                at_peak_table=table(peak,object_id),at_peak_sides=sides(peak,object_id),
                table_no_finger_window_s=(settled[-1]['time']-settled[0]['time']) if settled else 0,
                settled_object=delta(settled,lambda r:geom(r,object_id)['xyz']) if settled else None,
                final_tcp_from_release_mm=positions[-1]*1000))
        windows.append(dict(object_id=object_id,close_execution=ops[i]['receipt']['execution'],
            operations=list(range(i+1,finish+1)),known_prefix_steps=sum(o['end']-o['start'] for o in prefix),
            max_free_bilateral_rise_mm=max(geom(r,object_id)['xyz'][2]-z0 for r in holding)*1000,
            metrics=result,releases=releases))
    unknown=by_id[ops[-1]['receipt']['execution']]
    first=next(r for r in unknown if r['error'])
    receipt=ops[-1]['receipt']
    assert first['index']==receipt['first']['sample']==([2,22] if n==12 else [6,7])
    assert all(r['time']>=first['time'] for r in unknown if r['error'])
    assert unknown[-1]['terminal'] and len(unknown)==receipt['steps']*25+1
    bad_id=receipt['execution']
    dispatch=[e for e in log if e['kind']=='dispatch']
    assert dispatch[-1]['execution']==bad_id
    assert not [e for e in log if e['kind']=='effect' and e['execution']==bad_id]
    assert log[-1]['locked'] and log[-1]['unknown']
    unknown_report=dict(execution=bad_id,reported=receipt,raw_samples=len(unknown),first_error=first['index'],
        off_table_samples=sum(not table(r,21) for r in unknown),
        max_gap_mm=max(geom(r,21)['clearance'] for r in unknown)*1000,
        last_fingers=sides(unknown[-1],21),later_dispatches=0,confirmed_physical_stop=None)
    history=[]
    source_hashes={}
    for turn in range(1,1+sum(e['kind']=='charge' for e in log)):
        wp,rp=root/f'{turn}.wire',root/f'{turn}.response'
        w=json.loads(wp.read_bytes())
        m=w['messages'];reply=json.loads(rp.read_bytes())['choices'][0]['message']
        candidates=[x['content'] for x in m if x['role']=='user' and
                    isinstance(x.get('content'),str) and
                    x['content'].startswith(('Historical references ', 'Historical directory only.'))]
        assert len(candidates)<=1
        text=candidates[0] if candidates else ''
        refs=json.JSONDecoder().raw_decode(text[text.index('['):])[0] if '[' in text else []
        names=[t['function']['name'] for t in w['tools']]
        open_mode=next((c['function']['arguments'] for c in reply.get('tool_calls') or [] if c['function']['name']=='gripper'),None)
        history.append(dict(turn=turn,paged=text.startswith('Historical directory only.'),
            references=len(refs),references_with_original_index=sum('index' in x for x in refs),
            past_release_arguments=[x.get('index') for x in refs if 'hand_or_table' in str(x)],
            boundary_note='Active goal received at original message index 64.' in text,
            prior_execution_ids=[x['execution'] for x in refs if x.get('execution')],
            recall_available='recall' in names,gripper_available='gripper' in names,
            chosen_gripper_arguments=open_mode,active_task=m[1]['content'],
            usage=json.loads(rp.read_bytes())['usage']))
        for f in (wp,rp):source_hashes[f.name]=sha256(f.read_bytes()).hexdigest()
    for f in (log_path,root/'control/audit.jsonl',root/'evaluation/a11.jsonl'):
        source_hashes[str(f.relative_to(root))]=sha256(f.read_bytes()).hexdigest()
    record=dict(run=root.name,windows=windows,unknown=unknown_report,history=history,sources_sha256=source_hashes,
        scope='Independent original records. Completed-prefix metrics exclude final unknown. Context change co-occurs, no causal model claim or supervision label.')
    (OUT/'intermediate.json').write_text(json.dumps(record,indent=2,allow_nan=False))
    print('windows',[(w['object_id'],w['max_free_bilateral_rise_mm'],[(r['maximum_observed_tcp_from_release_mm'],r['table_no_finger_window_s']) for r in w['releases']]) for w in windows])
    print('unknown',unknown_report)
    print('paged',[(h['turn'],h['past_release_arguments']) for h in history if h['paged']])


if __name__=='__main__':
    import sys
    main(int(sys.argv[1]) if len(sys.argv)>1 else 12)
