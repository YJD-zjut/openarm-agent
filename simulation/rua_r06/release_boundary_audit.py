"""Compact read-only release-boundary summary.

This utility reports what the recorded samples establish at a release boundary. It
never replays a run, changes a guard, or promotes an unknown receipt.
"""
import json
from pathlib import Path


def summarize(run_dir):
    root = Path(run_dir)
    audits = [json.loads(x) for x in (root / 'control/audit.jsonl').read_text().splitlines()]
    releases = [a for a in audits if a.get('action') == 'release']
    if not releases:
        raise ValueError('no release audit')
    # A run may contain an earlier setup release and the target release.
    # Summarize the final recorded release without inferring anything about the earlier one.
    a = releases[-1]
    receipt = a.get('receipt', {})
    samples = a.get('samples', [])
    first = receipt.get('first')
    # Keep the terminal sample as an observation, but explicitly mark it untrusted
    # when the guard already found an earlier anomaly. This distinguishes a
    # recorded table contact from an independently verified stable release.
    terminal = {}
    try:
        frames = [json.loads(x) for x in (root / 'evaluation/a11.jsonl').read_text().splitlines()]
        rows = [x for x in frames if (x.get('key') == receipt.get('execution') or (isinstance(x.get('key'), list) and x['key'][0] == receipt.get('execution')))]
        if rows:
            last = rows[-1]
            terminal = {
                'sample': last.get('index'),
                'fingers_empty': not bool(last.get('fingers')),
                'object_links': {k: v.get('links') for k, v in last.get('objects', {}).items()},
                'guard_anomaly_preceded': first is not None,
                'not_independent_stability_evidence': first is not None,
            }
    except (OSError, ValueError, TypeError):
        terminal = {'unavailable': True}
    return {
        'run': root.name,
        'command': a.get('cmd'),
        'dispatch_support_is_not_inferred': True,
        'receipt_status': receipt.get('status'),
        'unknown': receipt.get('status') == 'unknown',
        'first_fault': first,
        'release_steps_recorded': receipt.get('steps'),
        'sample_count': len(samples),
        'audit_error': a.get('error') or None,
        'last_recorded_state': terminal,
        'scope': 'recorded release samples only; no task-success or model-error inference',
    }


def main():
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument('run')
    print(json.dumps(summarize(p.parse_args().run), indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
