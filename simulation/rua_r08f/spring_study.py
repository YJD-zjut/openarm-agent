"""Diagnostic-only joint spring comparison at four frozen lower starts.

Compare the proportional component of a joint impedance controller on a
position interface. This is not robosuite's full torque controller. Do not
infer a force reading or change the MuJoCo model, gain, or integrator.
"""
import json,os
from pathlib import Path
import numpy as np
from .timing_study import Timed,origins,drag,load,predicates


def spring(measured,goal,t,group):
    # A smooth transition in the decelerating half. The default local model
    # scales arm kp by three. Study the proportional component at 1x, keeping
    # damping unchanged. The installed servo still sees a position.
    s=np.clip(2*t-1.,0.,1.)
    fraction=(2./3.)*s*s*(3.-2.*s)
    affected={'arm':slice(0,4),'wrist':slice(4,7),'all':slice(0,7)}[group]
    value=goal.copy()
    value[affected]+=fraction*(measured[affected]-goal[affected])
    return value


class Yielding(Timed):
    lower_timing='full'

    def _integrate(self):
        stage=self.stages[-1]
        if stage['label']!='lower':return super()._integrate()
        k=len(self.drives)
        n=stage['duration_ms']
        previous=self.d.qpos[9:16].copy()
        original=self.d.ctrl[8:15].copy() if k<n else np.array(stage['q_goal'])
        cmd=spring(previous,original,(k+1)/n,self.group)
        limits=self.m.actuator_ctrlrange[8:15]
        if (not np.isfinite(cmd).all() or not (cmd>=limits[:,0]).all()
                or not (cmd<=limits[:,1]).all()):
            raise ValueError('spring limits')
        if not np.array_equal(cmd,original):
            if self.planner.check(self.d,[previous,cmd]):
                raise ValueError('spring sweep')
        self.drives.append((self.d.time,*previous,*original,*cmd))
        self.d.ctrl[8:15]=cmd
        return super()._integrate()


def case(job,tag,n,base,entry,group):
    s=Yielding(base,entry,job/f'{tag}-{n}-{group}')
    s.group=group
    s.drives=[]
    meta=entry[0]
    goal=np.asarray(meta['goal'])
    error=None
    try:s.move(goal,meta['slider'],'lower')
    except ValueError as exc:error=str(exc)
    finally:
        s.save()
        drives=np.array(s.drives)
        with (s.run/'commands.npy').open('xb') as f:np.save(f,drives,allow_pickle=False)
    result=dict(tag=tag,op=n,mode=group,error=error,locked=s.locked,steps=len(s.tape),
                conditions=predicates(s),observation=s.summary(),drag=drag(s.m,s.tape,s.observations))
    if len(drives):
        v=np.abs(drives[:,8:15]-drives[:,1:8])
        result.update(peak_original_error=float(v.max()),
            endpoint_error=float(max(abs(s.d.qpos[9:16]-goal))),
            max_modified_rad=float(np.max(abs(drives[:,15:22]-drives[:,8:15]))),
            peak_nominal_rad_per_s=float(1000*np.max(abs(np.diff(drives[:,8:15],axis=0)))),
            peak_applied_rad_per_s=float(1000*np.max(abs(np.diff(drives[:,15:22],axis=0)))))
    return result


def run(job):
    load()
    out=[]
    for tag,n,base,entry,high in origins():
        for group in ('all','arm','wrist'):out.append(case(job,tag,n,base,entry,group))
    return dict(job=job.name,code=(job/'code').read_text().strip(),cases=out,
                scope='Encoder-only spring component. Three groups vs F393 full. No release or live use.')


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    assert __debug__ and job.name=='R08OF394'
    print(json.dumps(run(job),indent=1,allow_nan=False))
