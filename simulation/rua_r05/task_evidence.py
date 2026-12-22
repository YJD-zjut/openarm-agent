"""Post-run physical windows from recorded task-boundary times, not task labels."""
import math

def window(rows, start_s, end_s):
    for value in (start_s,end_s):
        if type(value) not in (int,float) or not math.isfinite(value):
            raise ValueError('finite measured boundary required')
    if start_s>end_s:
        raise ValueError('reversed task boundary')
    times=[r['time'] for r in rows]
    if any(a>b for a,b in zip(times,times[1:])):
        raise ValueError('nonmonotonic physical record')
    # Exact recorded boundary must be available. No controller-rate conversion,
    # extrapolation or default-to-entire-trajectory fallback is allowed here.
    if start_s not in times or end_s not in times:
        raise ValueError('recorded boundary missing')
    return [r for r in rows if start_s<=r['time']<=end_s]
