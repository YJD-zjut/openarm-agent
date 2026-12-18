"""Panda simulation only. Attach evidence after the existing writer reconciles."""
from copy import deepcopy
from r03e_hold import LandingAware
from r01_d046 import residual

def describe(name, args, before, accepted, result):
    """Same end sample as the receipt. No simulator oracle or inferred force."""
    report = dict(request=dict(name=name,args=args), accepted=accepted,
                  start_step=before['steps'], start_s=before['time'],
                  force_N=None, load_transfer='unknown', settled='unknown')
    body = result.get('body')
    if not body or body['status'] != 'confirmed' or result['status']=='unknown':
        return dict(report,stop='unknown')
    facts=body['contact_checks']
    report.update(end_step=body['steps'],end_s=body['time'],
                  actual_steps=body['steps']-before['steps'],
                  actual_pose_source='receipt.body.eef/quat',
                  contact_source='Panda guard contact_checks at boundary',
                  stop=result['status'])
    if 'xyz' in accepted:
        report.update(residual(accepted,body))
    if name=='lower_until_support' and result['status']=='motion_completed':
        report.update(stop='contact_candidate' if facts['supported'] else 'pose_without_support',
                      last_target='invalidated')
    return report

class Feedback(LandingAware):
    _scope=None

    def call(self,call_id,name,args,state_id):
        if name not in ('move','lower_until_support','maintain_pose','gripper'):
            return super().call(call_id,name,args,state_id)
        if self._scope is not None:
            raise RuntimeError('nested writer')
        self._scope=dict(cid=call_id,name=name,args=deepcopy(args))
        try:
            return super().call(call_id,name,args,state_id)
        finally:
            self._scope=None

    def event(self,kind,**data):
        if kind=='authorized' and self._scope:
            self._scope.update(before=data['before'],accepted=data['target'])
        return super().event(kind,**data)

    def feedback(self,cid,result):
        ctx=self._scope
        if ctx and cid==ctx['cid'] and 'accepted' in ctx:
            info=describe(ctx['name'],ctx['args'],ctx['before'],ctx['accepted'],result)
            result=dict(result,physical_feedback=info)
        return super().feedback(cid,result)
