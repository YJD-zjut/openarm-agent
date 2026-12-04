#!/usr/bin/env python3
"""No hardware imports or I/O. Tests clock logic, never robot performance."""
import numpy as np
from shared_progress_clock_offline import Motion,QuinticReference,SharedClock
q0=np.zeros(7);q1=np.ones(7)*.04;ref=QuinticReference(q0,[Motion(1.,5.,q0,q1),Motion(11.,15.,q1,q0)],21.);levers=lambda q:np.ones(7)*.4
# Same incremental response, different constant static offsets => same clock.
a=SharedClock(ref,levers);b=SharedClock(ref,levers);tau=[];rates=[]
for i in range(1600):
 actual=ref.sample(max(0,i*.02-.5))[0];s=a.step(actual,ref.sample(a.tau)[0],.02);v=b.step(actual+np.linspace(-.04,.04,7),ref.sample(b.tau)[0],.02);assert abs(s['tau']-v['tau'])<1e-12 and abs(s['rate']-v['rate'])<1e-12;tau.append(s['tau']);rates.append(s['rate'])
 assert .35-1e-12<=s['rate']<=1+1e-12
assert tau[-1]==ref.end and np.min(rates)<.99
# No movement whatsoever: must finish, and recover in fixed-reference holds.
c=SharedClock(ref,levers);hold_rates=[]
for i in range(2400):
 old=c.tau;s=c.step(q0,ref.sample(c.tau)[0],.02);assert s['tau']>=old
 if 9<c.tau<10:hold_rates.append(c.rate)
 if c.tau==ref.end:break
assert c.tau==ref.end and min(hold_rates)>.98
# Explicitly constructed catch-up input verifies recovery without a static-error gate.
d=SharedClock(ref,levers)
for i in range(250):s=d.step(q0,ref.sample(d.tau)[0],.02)
previous=d.rate
for i in range(200):
 actual=d.ref.sample(d.tau)[0] if d.phase is None else d.origin+d.ref.sample(d.tau)[0]-d.ref.motions[d.phase].q0
 s=d.step(actual,ref.sample(d.tau)[0],.02)
assert d.rate>previous
# Analytic reference C2 endpoints; same clock shared by all7.
for motion in ref.motions:
 for x in [motion.start,motion.end]:
  q,v,acc=ref.sample(x);assert max(abs(v))<1e-12 and max(abs(acc))<1e-12
# Deliberate DLS redistribution: a nominally moving joint with no new wire
# movement must not force slowdown solely for nominal IK mismatch.
e=SharedClock(ref,levers)
for i in range(350):
 s=e.step(q0,q0,.02)
 assert abs(e.rate-1.)<1e-12
# Existing timing/freshness faults must be handled by the original protections;
# malformed prototype inputs are rejected, never hidden by a slow clock.
for bad_dt in [0.,.061]:
 try:e.step(q0,q0,bad_dt)
 except AssertionError:pass
 else:raise RuntimeError('Bad timing accepted')
print('PASS offline: static-bias invariance; positive bounded clock; no-motion finite completion; hold/catch-up recovery; common reference and endpoint continuity. No robot response predicted.')
