"""Read original accepted Panda inputs and the actual per-integrator record. No model/physics."""
from collections import Counter
import json
import math
from pathlib import Path
import sys

import numpy as np

from rua_r07bm.cross import ledger, rows, save
from rua_r07cm.panda_region import physical
from rua_r07m.panda import frames, one, sha, main_wires, chain, opposed


def handoff(raw, calls, turns, operations):
    by_turn = {}
    final = max(turns)
    actual = {rec['call_id'] for rec in operations.values() if 'turn' in rec}
    for ident, call in calls.items():
        n = call['turn']
        if call['tool'] not in ('gripper', 'move', 'lower_until_support', 'execute_pose') and ident not in actual:
            continue
        receipts = []
        for j in range(n + 1, final + 1):
            wire = json.loads(raw[str(j) + '.wire'])
            for m in wire['messages']:
                if m.get('role') == 'tool' and m.get('tool_call_id') == ident:
                    receipts.append((j, m['content']))
        value = receipts[0][1] if receipts else ''
        by_turn[ident] = dict(turn=n, tool=call['tool'], original_args=call['args'],
                              receipt_turns=[k for k, _ in receipts],
                              original_receipt_sha256=sha(value.encode()),
                              receipt_forms=dict(Counter(sha(s.encode()) for _, s in receipts)),
                              final_exact_echo=any(j == final and s == value for j, s in receipts))
    return by_turn


def review(root):
    tag = root.name
    run, raw, manifest, reg, ev, events = ledger(tag, root)
    assert reg['source'] == 'autonomous'
    assert not events[-1]['unknown']
    task = one(ev['current_user_task'])
    assert task['task'] == reg['task'] and sha(task['task'].encode()) == reg['task_sha256']
    if tag == 'R08S001':
        assert reg['code'].startswith('238940aa')
        assert task['task'].strip() == Path(__file__).with_name('relocate.txt').read_text().strip()
    ops = rows(raw['control/audit.jsonl'])
    clock = rows(raw['clock.jsonl'])
    p, neighbor = physical(raw, ops, clock)
    refs = frames(raw, clock, neighbor)
    totals, turns, calls, receipts = main_wires(raw, ev, task, refs)
    windows = chain(ev, ops, clock, refs, turns, calls, receipts, p)
    exposures = handoff(raw, calls, turns, p['operations'])
    samples = rows(raw['evaluation/a11.jsonl'])
    trace = samples[ops[0]['scans']+1:]
    assert trace and len(trace) == sum(o['scans'] + 1 for o in ops[1:])
    # Deduplicate a possible contact manifold on a single support. Never require one point.
    support = [set(e['objects']['19']['links']) == {1} and not any(f[1] == 19 for f in e['fingers'])
               for e in trace]
    k = len(trace)
    while k and support[k-1]:
        k -= 1
    start = np.array(trace[0]['objects']['19']['xyz'])
    end = np.array(trace[-1]['objects']['19']['xyz'])
    segment = []
    for key, op in p['operations'].items():
        if 'turn' not in op:
            continue
        seq = [r for r in trace if r['key'][0] == key]
        assert seq and len(seq) == op['measured_steps'] * 25 + 1
        first = np.array(seq[0]['objects']['19']['xyz'])
        last = np.array(seq[-1]['objects']['19']['xyz'])
        echo = exposures[op['call_id']]
        segment.append(dict(turn=op['turn'], command=op['cmd'], tool=op['tool'],
            execution=key, status=op['receipt'], echo_turn=op['echo_turn'],
            exact_echo_at_final=echo['final_exact_echo'], end_step=windows[key]['end'],
            rows=len(seq), opposed=sum(opposed(e) for e in seq),
            opposed_end=opposed(seq[-1]), support_end=sorted(set(seq[-1]['objects']['19']['links'])),
            delta_mm=((last-first)*1000).tolist(), fingers_end=seq[-1]['fingers'],
            observed_frames=len(windows[key]['seen']), projected=op['show']))
    terminal = dict(terminal_links=trace[-1]['objects']['19']['links'],
                    table_only_s=trace[-1]['time']-trace[k]['time'] if k < len(trace) else 0,
                    final_separation_m=math.dist(end, trace[-1]['tcp']),
                    xy_mm=1000*math.dist(start[:2], end[:2]))
    assert abs(terminal['table_only_s'] - p['tail_s']) < 1e-5
    summary = {k:v for k,v in p.items() if k not in ('operations', 'closures')}
    report = dict(run=run, manifest=manifest, code=reg['code'], status=reg['worktree_status'],
        task=task['task'],cost=totals, frames=len(refs), projected_frames=sum(bool(x['main_turns']) for x in refs.values()),
        physical=summary, segments=segment, reachability=exposures, terminal=terminal,
        tools={str(t):v['tools'] for t,v in turns.items()}, answer=ev['answer'][-1]['text'],
        wall_s=(events[-1]['wall_ns']-min(r['wall_ns'] for r in events if r.get('wall_ns')))/1e9)
    save(tag+'.json',report)
    print(tag,totals['requests'],len(segment),terminal,flush=True)


if __name__ == '__main__':
    review(Path(sys.argv[1]))
