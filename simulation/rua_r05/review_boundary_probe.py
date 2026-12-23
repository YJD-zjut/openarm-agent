"""Replay a delayed consumer against actual archived packets, no model or actuator."""
import json
from pathlib import Path
import sys
import tempfile
from threading import Event
from unittest.mock import patch
from rua_r05 import duplex


def probe(root, step):
    clock = list(map(json.loads,(root/'clock.jsonl').read_bytes().splitlines()))
    last = next(e['ns'] for e in clock if e['kind']=='sample' and e['step']==47)
    start = next(e['ns'] for e in clock if e['kind']=='input' and e['step']==step+1)
    done = Event()
    done.started_ns = start
    done.returned_ns = last
    done.set()
    calls = []
    def record(folder, wire, info, *args, **kwargs):
        source = info['source']
        calls.append(dict(step=source['step'],capture_ns=source['capture_ns']))
        raise RuntimeError('probe intercept before HTTP')
    with tempfile.TemporaryDirectory() as tmp, patch.object(duplex,'request',record):
        r = duplex.review(root,Path(tmp)/'review',step,'boundary check',done)
    return dict(after_step=step, start_ns=start, end_ns=last, intercepted=calls, status=r['status'])


if __name__=='__main__':
    print(json.dumps([probe(Path(sys.argv[1]),s) for s in (10,45)],indent=2))
