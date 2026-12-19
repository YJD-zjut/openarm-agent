"""Isolated worker-only journal. Never consult evaluation files or task labels."""
import json
from r01_reconcile import REV, digest, require


def confirm(run, binding, cmd, start, data, proof, *, window=False):
    # Single writer, one fresh run directory. Worker closes before READY.
    # No polling: missing, stale and ambiguous records fail this dispatch.
    path = run/'control'/'audit.jsonl'
    raw = path.read_bytes()
    require(raw.endswith(b'\n'))
    rows = [json.loads(line) for line in raw.splitlines()]
    require(len(rows)>=2 and rows[0]['receipt']['execution']=='init')
    seen=set()
    end=0
    for i,row in enumerate(rows):
        r=row['receipt']
        require(row['revision']==REV and r['execution'] not in seen)
        seen.add(r['execution'])
        require(type(r['steps']) is int and r['steps']>=0)
        require(row['start']==end and row['end']==end+r['steps'])
        end=row['end']
        if i<len(rows)-1:
            if window and row['error']:
                from r01_d046 import partial,transferable
                require(partial(row) and transferable(row))
            else:require(not row['error'])
            require(not row['errors'] and not r['first'])
            require(r['status']=='segment_finished')
    require(binding==dict(execution=r['execution'],revision=REV))
    require(row['start']==start and end==int(data['steps']))
    require(digest(cmd)==digest(row['cmd']))
    expected=dict(**binding,steps=r['steps'],command_hash=digest(cmd),
                  audit_hash=digest(row),status=r['status'],
                  first=(r['first'] or {}).get('reason'),stop_confirmed=None)
    require(digest(expected)==digest(proof))
    require(not row['errors'] and r['stop_confirmed'] is None)
    require(r['status']==('interrupted' if r['first'] else 'segment_finished'))
    require(str(data['error'])==(row['error'] or ('contact_latch' if r['first'] else '')))
    # Default remains exactly 12. A pulse binds to the audited request.
    if 'grip' in cmd and not data['error'] and r['status']=='segment_finished':
        from r01_a11_guard import reserve
        require(r['steps']==reserve(cmd))
