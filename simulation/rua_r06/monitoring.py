"""Explicit pixel-watch scope for existing isolated sensor workers.

No geometry grants or load inference. Reuse the original verified loaded state
and OSC braking implementation. Legacy cue transfers keep their old scope.
"""
from r04b_watchdog import validate


def accept(cmd, *, legacy_transfer, sensor, continuous, closed, facts):
    if 'watch_pixel' not in cmd:return False
    validate(cmd['watch_pixel'])
    if set(cmd)!={'xyz','quat','watch_pixel'}:
        raise ValueError('watched translation only')
    if not (continuous and (legacy_transfer or sensor) and closed and
            facts==dict(empty=False,supported=False,opposed_recent=True)):
        raise ValueError('watch requires verified airborne hold and supported worker')
    return True
