"""Compare a self-chosen contact reference with the measurements later requested.

One derived reference for the latest confirmed operation with visible evidence.
Retiring it does not delete exposures or change authorization. No object assignment,
task, score, completion threshold or motion is computed here.
"""
from dataclasses import dataclass
from time import monotonic_ns
import numpy as np

from .observed_motion import Predicted
from .episode import main
from .visible_change import pin, bundle, residual


@dataclass(frozen=True)
class Reference:
    frame: object
    index: int | None
    pixel: tuple | None
    xyz: tuple
    region: tuple
    attempt: str | None = None


def source(s,name,args):
    if name=='execute_grasp_attempt':
        sid,cam,index=s.previews[args['preview_id']]
        pixel=None
    elif name=='execute_robot_action' and args.get('gripper_command')=='close':
        _,sample=s.targets[args['contact_ref']]
        sid=sample['source']['snapshot_id']
        cam=sample['source']['camera']
        index=sample['index']
        pixel=tuple(sample['pixel']) if index is None else None
    else:
        return
    s.current(sid)
    obs=s.cameras_by_id[sid,cam]
    if obs.identity.camera!=cam or obs.identity.snapshot_id!=sid or obs.identity.time_s!=s.d.time:
        raise ValueError('source_time')
    if pixel is not None:
        x,y=pixel
        if not obs.view.valid[y,x]:
            raise ValueError('no_pixel_depth')
        points=(np.array([y]),np.array([x]))
        xyz=obs.view.xyz[y,x]
    else:
        if type(index)!=int or not 0<=index<len(s.views[cam]):
            raise ValueError('source_index')
        points=s.members[cam][index]
        xyz=s.views[cam][index]['top']
    measured=pin(s.run.name,len(s.ops),obs,[points])
    return Reference(measured,index,pixel,tuple(float(v) for v in xyz),measured.regions[0])


def bind(ref,result):
    from dataclasses import replace
    if (ref is None or result.get('observation_before')!=ref.frame.sid or
        result.get('status')!='completed' or result.get('partial') or result.get('halted')
        or result.get('execution_unknown') or not result.get('attempt_id') or
        result.get('operation_number')!=ref.frame.operation+1):
        return None
    return replace(ref,attempt=result['attempt_id'])


def relate(ref, frames, observed, tcp):
    f=ref.frame
    if (not ref.attempt or not frames or len(frames)!=len(observed)
        or len({v.camera for v in frames})!=len(frames)
        or len({(v.sid,v.operation,v.ts) for v in frames})!=1 or
        any((v.run,v.body,v.frame)!=(f.run,f.body,f.frame) or v.sid==f.sid or
            v.ts<=f.ts or v.operation<=f.operation or v.camera not in observed or
            len(observed[v.camera])!=len(v.regions) for v in frames)):
        raise ValueError('unrelated_measurements')
    def relative(xyz):
        d=np.asarray(xyz)-ref.xyz
        if d.shape!=(3,) or not np.isfinite(d).all():
            raise ValueError('unmeasured')
        return np.round(d*1000,2).tolist()
    def view(v):
        r=residual(ref.region,v)
        return dict(valid_rays=r['valid'],dz_mm=r.get('dz_mm'),rgb_mae=r.get('median_rgb_mae'),
                    current_surface_offsets_mm=[relative(p['top']) for p in observed[v.camera]])
    if isinstance(tcp,dict):
        tcp=[tcp[k] for k in 'xyz']
    return dict(past=dict(attempt=ref.attempt, snapshot=f.sid, camera=f.camera, index=ref.index,
                     pixel=ref.pixel,sim_s=round(f.ts,6),measured_base_m=np.round(ref.xyz,6).tolist(),
                     visible_pixels=ref.region[0]),
            current_snapshot=frames[0].sid, tcp_offset_mm=relative(tcp),
            views={v.camera:view(v) for v in frames},
            meaning='Latest completed contact command reference, not a hold or object ID. '
            'Base offsets = current minus past measured point, in camera list order. '
            'Old region reprojection depth residual p10/50/90: negative nearer, positive farther; '
            'null unknown. Occlusion and motion possible. No identity match or permission.')


class Referenced(Predicted):
    """Use the current original API; no functions are added, removed or required."""
    history=None

    def call(self,sim,name,args,events):
        contact = (name=='execute_grasp_attempt' or
                   name=='execute_robot_action' and args.get('gripper_command')=='close')
        event=None
        anchor=None
        if contact:
            event={'scope':'contact_source','start_ns':monotonic_ns()}
            try:
                anchor=source(sim,name,args)
            except Exception as exc:
                event['missing_source']=type(exc).__name__
            event['source_end_ns']=monotonic_ns()
        # Writer exceptions and unknown outcomes are never caught by the reader.
        result=super().call(sim,name,args,events)
        if not isinstance(result,dict):
            return result
        if contact:
            if result.get('attempt_id') or result.get('execution_unknown') or result.get('halted'):
                self.history=bind(anchor,result)
            event.update(attempt=result.get('attempt_id'),
                         usable_history=self.history.attempt if self.history else None)
        if name=='get_robot_snapshot' and self.history and result.get('snapshot_id'):
            event={'scope':'requested_observation','start_ns':monotonic_ns()}
            try:
                sid=result['snapshot_id']
                sim.current(sid)
                frames=bundle(sim)
                if (sid!=frames[0].sid or result['operation_number']!=len(sim.ops) or
                        sim.ops[self.history.frame.operation]['attempt_id']!=self.history.attempt):
                    raise ValueError('broken_history')
                data=relate(self.history,frames,result['surfaces'],result['tcp_position_base_m'])
                event.update(source_sha=self.history.frame.digest,current_sha={v.camera:v.digest for v in frames},
                             dest=sid,attached_ns=monotonic_ns())
                result=dict(result,measured_reference=data)
            except Exception as exc:
                event['unavailable']=type(exc).__name__
        if event is not None:
            events.setdefault('measurement_reads',[]).append(event)
        return result


if __name__=='__main__':
    main(Referenced)
