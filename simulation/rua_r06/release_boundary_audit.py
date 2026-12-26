"""Read-only release-boundary fact extractor.

It separates command issuance, guard anomaly, terminal observation and withdrawal
receipt. It never replays a run or converts unknown into success/failure.
"""
import json
from pathlib import Path


def _frames(root, execution):
    path = root / 'evaluation/a11.jsonl'
    if not execution or not path.exists():
        return []
    out = []
    for line in path.read_text().splitlines():
        row = json.loads(line)
        key = row.get('key')
        if key == execution or (isinstance(key, list) and key and key[0] == execution):
            out.append(row)
    return out


def summarize(run_dir):
    root = Path(run_dir)
    audits = [json.loads(x) for x in (root / 'control/audit.jsonl').read_text().splitlines()]
    releases = [a for a in audits if a.get('action') == 'release']
    if not releases:
        raise ValueError('no release audit')
    release = releases[-1]
    receipt = release.get('receipt') or {}
    execution = receipt.get('execution')
    rows = _frames(root, execution)
    first = receipt.get('first')
    terminals = [row for row in rows if row.get('terminal') is True]
    terminal = (terminals[0] if len(terminals) == 1 and terminals[0] is rows[-1]
                and all(r.get('key') == rows[-1].get('key') for r in rows) else None)
    withdraw = [a for a in audits if a.get('action') in ('move', 'withdraw') and
                a.get('start', 0) >= release.get('end', 0)]
    return {
        'run': root.name,
        'command_issued': release.get('cmd'),
        'command_range': [release.get('start'), release.get('end')],
        'receipt': {
            'status': receipt.get('status'),
            'steps': receipt.get('steps'),
            'unknown': receipt.get('status') == 'unknown',
            'first_guard_anomaly': first,
            'audit_error': release.get('error') or None,
        },
        'terminal_observation': None if terminal is None else {
            'sample': terminal.get('index'),
            'contact_pairs_empty_observation': (None if 'fingers' not in terminal or not isinstance(terminal.get('fingers'), list)
                                             else len(terminal['fingers']) == 0),
            'contact_pairs_empty_is_not_gripper_state': True,
            'object_links': {k: v.get('links') for k, v in terminal.get('objects', {}).items()},
            'terminal_flag': terminal.get('terminal'),
            'preceded_by_guard_anomaly': first is not None,
            'stability_claim_allowed': False,
            'stability_evidence_status': 'not_assessed_by_this_audit',
        },
        'post_release_motion_records': [
            {'action': a.get('action'), 'start': a.get('start'), 'end': a.get('end'),
             'status': (a.get('receipt') or {}).get('status')}
            for a in withdraw
        ],
        'scope': 'facts from recorded samples only; no task-success, model-error, or stability inference beyond explicit fields',
    }


def main():
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument('run')
    print(json.dumps(summarize(p.parse_args().run), indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
