"""Read-only follow-up to the R08X15 failed timing check and T003/T004."""
from pathlib import Path
import json
import math
import os
import sys

import numpy as np

from rua_r07bm.cross import ledger, rows
from rua_r07m.panda import frames, main_wires, one, canonical
from .panda_motion import source, raw, effect, skeleton, err


def timeline(root):
    run, files, index, reg, ev, history = ledger(root.name, root)
    ops = rows(files['control/audit.jsonl'])
    clock = rows(files['clock.jsonl'])
    inputs = {e['step']: e for e in clock if e['kind']=='input'}
    center = rows(files['evaluation/a11.jsonl'])[ops[0]['scans']]['objects']['21']['xyz']
    ref = frames(files, clock, center)
    costs, turns, calls, receipts = main_wires(files, ev, one(ev['current_user_task']), ref)
    records = []
    for o, d in zip(ops[1:], ev['dispatch'], strict=True):
        key = d['execution']
        w = one(e for e in ev['latest_window'] if e['execution']==key)
        eid = one(e['decision'] for e in ev['execution'] if e['id']==key)
        intent = one(e for e in ev['decision'] if e['id']==eid)
        a = one(e for e in ev['authorized'] if e['decision']==eid)
        b = one(e for e in ev['boundary'] if e['execution']==key)
        call_id = intent['intent']['call_id']
        t = calls[call_id]['turn']
        assert key==o['receipt']['execution'] and d['cmd']==o['cmd']
        assert call_id==w['call_id'] and b['proof']['command_hash']==canonical(o['cmd'])
        assert b['proof']['audit_hash']==canonical(o)
        stamps = dict(preflight=turns[t]['preflight_ns'],delivery=turns[t]['accepted_ns'],
                      started=w['started_ns'],authorized=a['wall_ns'],dispatch=d['wall_ns'],
                      first=inputs[o['start']+1]['ns'],last=inputs[o['end']]['ns'],
                      boundary=b['wall_ns'],returned=w['returned_ns'],next_preflight=turns[t+1]['preflight_ns'])
        keys = list(stamps)
        inversions = {f'{k} > {l}':stamps[k]-stamps[l] for k,l in zip(keys,keys[1:]) if stamps[k]>stamps[l]}
        rec = dict(turn=t,execution=key,call=call_id,tool=calls[call_id]['tool'],start=o['start'],end=o['end'],
                   status=o['receipt']['status'],stamps=stamps,inversions_ns=inversions)
        if inversions:
            print(rec,flush=True)
        records.append(rec)
    return dict(run=run,source=reg['code'],costs=costs,timing=records)


def reverse(root):
    trials = {}
    for tag in ('R08S005','R08T003','R08T004'):
        run, _, ev, history = source(root/tag)
        stats, ops, q, contacts, terminal = raw(run,ev,history)
        if tag=='R08S005':
            body = skeleton(run/'actual.xml')
            body.reset(np.r_[q[9],.02,-.02])
            parent = q.copy()
            parent_entries = (run/'evaluation/trace.jsonl').read_bytes().splitlines(keepends=True)
            last = 263
        else:
            assert not ev['preflight']
            last = 263 if tag=='R08T003' else 317
            entries = (run/'evaluation/trace.jsonl').read_bytes().splitlines(keepends=True)
            assert np.array_equal(q[:last],parent[:last]) and parent_entries[:last]==entries[:last]
            ret = ops[-1]
            assert ret['start']==last and ret['end']==last+54
            stats['feedback'] = ret
            stats['original_goal_mm_rad'] = err(body,parent[160],ret['cmd'])
            stats['actual_mm_rad'] = err(body,q[-1],ret['cmd'])
            stats['actual_q4'] = float(q[-1,3])
            stats['largest_q_delta_rad'] = float(abs(q[-1]-parent[160]).max())
            stats['actual_fk_terminal_disagreement_mm'] = math.dist(body.fk(q[-1])[0],terminal[-1])*1000
            stats['bodies_after_divergence'] = {str(n):effect(contacts[last*25:,i]) for i,n in enumerate((19,21))}
            print(tag,last,stats['original_goal_mm_rad'],stats['actual_mm_rad'],stats['actual_q4'],ret['error'],flush=True)
        stats['matched_trace_steps'] = last
        trials[tag] = stats
    for key in ('trace_prefix','solver_prefix_except_id','xml_sha'):
        assert len({t[key] for t in trials.values()})==1
    return trials


if __name__=='__main__':
    mode,folder=sys.argv[1:]
    result={'timeline':timeline,'reverse':reverse}[mode](Path(folder))
    (Path(os.environ['R04_OUTPUT'])/(mode+'.json')).write_text(json.dumps(result,indent=2,allow_nan=False))
