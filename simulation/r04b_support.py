"""H09 isolated: expose the existing release prerequisite before dispatch. Never grant."""
from r03d_support import tabletop
from r01_a11_guard import scan

def pair(scope):
    body=scope.track.body
    if body is None:return None
    # Same state clock, different evaluation phases. No mj_forward on live data.
    def check(d):
        _,frame=scan(scope.m,d,scope.parts)
        return tabletop(frame,body)
    return dict(terminal_position=check(scope.copy),dispatch_table=check(scope.d),
                sim_s=float(scope.d.time))

def check(cmd,proof,sim_s):
    if cmd.get('release_continuity')!='supported_open':return
    if not proof or proof['sim_s']!=sim_s or proof['dispatch_table'] is not True:
        raise ValueError('supported_open dispatch table contact unconfirmed; terminal geometry alone is insufficient')
