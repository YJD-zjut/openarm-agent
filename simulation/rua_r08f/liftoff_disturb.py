"""F293. Simulated grip disturbances in a closed, matched physical transition.

The stimuli are applied solely to copies outside the live control process.
Do not expose actuator forces, model poses or contact state to the pilot.
"""
from hashlib import sha256
import json,os
from pathlib import Path
import numpy as np
from model import axes
from .liftoff_stress import capture,check,probe,run


def cases():
    zero=np.zeros(3)
    yield 'rest',0,'prop',zero,0.,1
    for after,label in enumerate(('transition','air')):
        for amp in (.1,.25,.5,1.):
            yield label+'-'+str(amp),after,'jaws',zero,amp,5
    # A hand disturbed along the table with a constant small downward component.
    for u,name in ((0,'long'),(1,'cross')):
        for w in (8.,32.,64.,128.):
            yield name+'-'+str(w),0,'hand',w*axes[:,u]-16.*axes[:,2],0.,5
    # A pull on the payload rather than the whole gripper.
    for w in (20.,80.,160.):
        yield 'pull-'+str(w),1,'prop',w*axes[:,1],0.,5


def evaluate(job):
    check(__debug__ and job.name=='R08OF293','registered comparison')
    prev=Path('runs/r08-jobs/R08OF291/lift.npz')
    h=sha256(prev.read_bytes()).hexdigest()
    check(h+'  '+str(prev) in Path('rua_r08f/F291/originals.sha256').read_text().splitlines(),'tape hash')
    tape,cls=capture()
    base=run(job,cls)
    check(base['status']=='completed' and not base['locked'] and len(tape)==1101,'baseline')
    with np.load(prev,allow_pickle=False) as z:
        for k in ('q','dq','ctrl'):
            check(np.array_equal(z[k],[r[k] for r in tape[1:]]),'reference '+k)
    results=[probe(job,tape,x) for x in cases()]
    return dict(base,prior_tape=h,exact_reference_samples=len(tape)-1,cases=results,
        scope='Independent perturbations, not closed-loop decisions. Wrench is a stimulus, not an input. '
        'Stops terminate immediately. Logged jaw sum is travel, not a calibrated contact gap.')


if __name__=='__main__':
    print(json.dumps(evaluate(Path(os.environ['R04_OUTPUT'])),allow_nan=False,indent=1))
