"""Best-effort request-local CUDA accounting; never synchronizes or changes allocation."""
import json
import os
from pathlib import Path
import time


def record_resources(journal, phase, cuda, device):
    """Separate diagnostic artifact, not generation progress or a cancellation rule.

    Deliberately avoid reset_peak_memory_stats, empty_cache, synchronize, tensor
    copies and memory_snapshot. Peak values are worker-lifetime, not request peak.
    Any diagnostic failure must not hide the original model exception/result.
    """
    try:
        identity=dict(journal.identity)
        if identity['worker_pid']!=os.getpid():
            raise ValueError('resource worker identity mismatch')
        stats=cuda.memory_stats(device)
        free,total=cuda.mem_get_info(device)
        keys=('allocated_bytes.all.current','allocated_bytes.all.peak',
              'reserved_bytes.all.current','reserved_bytes.all.peak',
              'active_bytes.all.current','inactive_split_bytes.all.current',
              'num_alloc_retries','num_ooms')
        row=dict(identity=identity,phase=phase,wall_ns=time.time_ns(),
                 monotonic_ns=time.monotonic_ns(),device=str(device),
                 visible_devices=os.environ.get('CUDA_VISIBLE_DEVICES'),
                 allocator={k:int(stats[k]) for k in keys if k in stats},
                 device_free_bytes=int(free),device_total_bytes=int(total),
                 scope='Allocator accounting, worker-lifetime peaks; not independent process residency, request-only peak or model progress. No resource cutoff.')
    except Exception as exc:
        row=dict(identity=dict(journal.identity),phase=phase,wall_ns=time.time_ns(),
                 diagnostic_error=type(exc).__name__,reason=str(exc)[:300])
    try:
        with (Path(journal.path)/'resources.jsonl').open('a') as stream:
            stream.write(json.dumps(row,allow_nan=False)+'\n')
    except Exception:
        return False
    return 'diagnostic_error' not in row
