"""Offline task predicates. None means unresolved, never a negative label."""
import math

def conjunction(items):
    items=list(items)
    if any(x is False for x in items):
        return False
    if not items or any(x is not True for x in items):
        return None
    return True

def effect(kind, rows, *, after, forbidden=None, report=None, control=None, termination=None):
    rows=[r for r in rows if r['step']>after]
    if kind not in ('observe','lift','place','slide'):
        raise ValueError(kind)
    result=dict(goal=None,forbidden=forbidden,report=report,control=control,
                termination=termination,window_s=None,valid=None)
    def finish(ok):
        result['goal']=ok
        result['valid']=conjunction([ok,None if forbidden is None else not forbidden])
        return result
    if not rows:
        return finish(None)
    last=rows[-1]
    if kind=='observe':
        return finish(conjunction(last.get(k) for k in ('frame','identity','jaw_ok','contact_free')))
    if kind=='slide':
        return finish(conjunction([last.get('inside')]+[r.get('supported') for r in rows]))
    def frame(x):
        if kind=='place':
            return conjunction(x.get(k) for k in ('inside','basket','free'))
        z=x.get('lift_mm')
        return conjunction([x.get('bilateral'),x.get('unsupported'),
                            z>=30 if z is not None and math.isfinite(z) else None])
    window=[]
    for r in reversed(rows):
        if window and (window[-1]['step']!=r['step']+1 or
                       not math.isclose(window[-1]['time']-r['time'],.05,abs_tol=1e-7)):
            return finish(False if frame(last) is False else None)
        window.append(r)
        result['window_s']=last['time']-r['time']
        if result['window_s']>=.25-1e-8:
            break
    if frame(last) is False:
        return finish(False)
    if result['window_s']<.25-1e-8:
        return finish(None)
    ok=conjunction(frame(x) for x in window)
    if kind=='place' and ok:
        points=[x.get('xyz') for x in window]
        if any(p is None or len(p)!=6 or not all(map(math.isfinite,p)) for p in points):
            return finish(None)
        spans=[max(a)-min(a) for a in zip(*points)]
        result['drift_mm']=1000*max(math.hypot(*spans[:3]),math.hypot(*spans[3:]))
        ok=result['drift_mm']<=3
    return finish(ok)
