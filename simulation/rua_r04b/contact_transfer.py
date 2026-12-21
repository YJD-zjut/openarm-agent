"""Paired developer ablation only. Keep cold-start physics identity in each run."""
import sys
import backend
from backend import mj,put
from rua_r04b.decision import Policy,task
from rua_e.tasks import HOLDOUT
from rua_f.score import score

key,mode=sys.argv[1:]
assert key in ('E03','E04') and key not in HOLDOUT
assert mode in ('native','multi') and mj.__version__=='3.6.0'
exp=Policy('ordinary')
exp.key=key
cfg,api,_,_=exp.setup()
assert cfg==task(key,'hold')[0]
original=backend.make
bit=int(mj.mjtEnableBit.mjENBL_MULTICCD)
def build(cfg):
    m=original(cfg)
    assert not m.opt.enableflags & bit
    if mode=='multi':
        m.opt.enableflags |= bit
    return m
backend.make=build
try:
    s=exp.sim_class(cfg)
finally:
    backend.make=original
print('paired',s.run.name,flush=True)
events=dict(calls=[],observations=[],search=[])
def call(name,**args):
    exp.validate_arguments(s,name,args,exp.tools_for(s,api))
    out=exp.call(s,name,args,events)
    print(name,out.get('status'),out.get('reason'),out.get('error'),flush=True)
    return out
try:
    assert bool(s.m.opt.enableflags & bit)==(mode=='multi')
    put(s.run/'engine.json',dict(version=mj.__version__,mode=mode,enable=int(s.m.opt.enableflags),
        disable=int(s.m.opt.disableflags),dt=s.m.opt.timestep,bit=bit,case=key,agent=False))
    exp.started(s)
    sid=call('get_robot_snapshot')['snapshot_id']
    channel=2 if key=='E03' else 1
    def chroma(view):
        rgb=list(map(float,view['rgb']))
        return 3*rgb[channel]-sum(rgb)
    idx=max(range(len(s.views['d415'])),key=lambda i:chroma(s.views['d415'][i]))
    print('developer',channel,idx,s.views['d415'][idx]['rgb'])
    preview=call('prepare_grasp_preview',snapshot_id=sid,view='d415',index=idx)
    if preview.get('options'):
        call('execute_grasp_attempt',preview_id=preview['options'][0]['preview_id'],after_operation=0)
finally:
    s.close()
print(score(s.run))
