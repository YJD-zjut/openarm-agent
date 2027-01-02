"""Optional Panda empty-motion evidence. No evaluation, actuation or selection."""
from time import monotonic
import numpy as np
from .free_osc import visible, free, robot, cloud_tree, sweep


def describe(path,hits):
    first=hits[0] if hits else None
    report=dict(
        basis='Empty hand, open drive. Direct OSC estimate vs current visible depth at pixel centers. Finger sweeps only; not clearance, contact proof or execution.',
        reached_in_estimate=bool(path['converged']),
        intervals_with_overlap=len(hits),
    )
    if first:
        i=first['end_index']
        report.update(
            first_sweep_ends_at_update=i,
            estimated_tcp_world_m=np.round(path['xyz'][25*i],5).tolist(),
            parts=sorted({g.removeprefix('gripper0_').removesuffix('_collision')
                          for row in hits for g in row['points']}),
            interpretation='Finger may meet a surface during approach, even with a clear endpoint. New object contact before closing can stop motion. Direct and delegated routes remain available.')
    return report


def forecast(raw,data,target,*,pad_depth=False):
    """No object geometry, predicted trajectories from measurements only."""
    packet=visible(data)
    q=np.r_[packet['arm_q'],packet['jaw']]
    path=free(raw,q,packet['dq'],packet['eef'],packet['quat'],target)
    s=robot(raw,q)
    views={} if pad_depth else None
    hits=sweep(s,cloud_tree(s,packet,views_out=views),path['q'])
    report=describe(path,hits)
    detail=dict(scratch_integrations=len(path['xyz'])-1,hits=hits)
    if pad_depth and path['converged']:
        from .pad_projection import project,describe as summarize
        try:
            # sweep leaves the robot-only workspace at the final predicted FK.
            detail['projection']=project(s,views)
            report['pad_projection']=summarize(detail['projection'])
        except (ValueError,ArithmeticError,KeyError):
            detail['projection_missing']=True
    return report,detail


class OpenMotion:
    """Dispatch fixes jaw drive mode. An empty contact tracker does not."""
    _open_drive=True  # verified continuous Panda reset (ten opening updates)

    def event(self,kind,**data):
        event=super().event(kind,**data)
        if kind=='dispatch' and 'grip' in data['cmd']:
            cmd=data['cmd']
            self._open_drive=cmd['grip']==-1 and 'drive_steps' not in cmd
        return event

    def applicable(self,result):
        if (self.unknown or self.readonly or self.log.inflight or self.diagnostic
                or not self._open_drive or result.get('status')!='read'
                or result.get('fresh') is False or not self.snapshot):
            return False
        rec=self.plans.get(result.get('ref'))
        if not rec or result.get('prediction')!=rec['prediction']:
            return False
        state=self.current()
        return (state['contact_checks']['empty'] is True and state['status']=='confirmed'
                and not state['locked'] and state['id']==rec['state']==result.get('state')
                and self.snapshot['snapshot_id']==rec['snapshot']==result.get('snapshot')
                and self.check_binding(rec,state,True))

    def feedback(self,cid,result):
        if 'prediction' in result and self.applicable(result):
            ref=result['ref']
            start=monotonic()
            stamp=dict(ref=ref,cid=cid,snapshot=result['snapshot'],state=result['state'])
            try:
                view,details=forecast((self.arm.run/'source.xml').read_bytes(),
                                      self.arm.data,result['prediction']['target'],
                                      pad_depth=getattr(self,'pad_depth',False))
            except (ValueError, KeyError, RuntimeError, ImportError, OSError, ArithmeticError) as e:
                self.event('osc_estimate_missing',**stamp,seconds=monotonic()-start,
                           reason=type(e).__name__,detail=str(e))
            else:
                self.event('osc_estimate',**stamp,seconds=monotonic()-start,public=view,**details)
                result=dict(result,unloaded_direct_osc=view)
        return super().feedback(cid,result)
