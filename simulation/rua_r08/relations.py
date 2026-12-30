"""Same-capture depth components vs planned pad envelopes. No semantic assignment."""
import numpy as np

def signed_span(a,b):
    """Intersection length per world axis, negative for separation. Same units."""
    return np.minimum(a[1],b[1])-np.maximum(a[0],b[0])

def compare(hand, samples, *, spans=False):
    from rua_r07b.spatial import pad_bounds
    p=pad_bounds(hand)
    if p.shape!=(2,3) or not np.all(p[0]<=p[1]):raise ValueError('invalid pad bounds')
    rows=[]; lengths=[]
    for ix,receipt in samples:
        bounds=receipt.get('visible_region',{}).get('inner_world_min_max_m')
        if bounds is None:continue
        b=np.asarray(bounds,float)
        if b.shape!=(2,3) or not np.isfinite(b).all() or not np.all(b[0]<=b[1]):continue
        # Positive: projected pads entirely beyond visible samples on this world axis.
        # Negative: entirely before them. Zero: projected intervals intersect.
        sep=np.maximum(p[0]-b[1],0)-np.maximum(b[0]-p[1],0)
        if spans:lengths.append([ix,*(1000*signed_span(p,b)).round(2).tolist()])
        q=receipt['query']
        rows.append([ix,q['camera'],q['x'],q['y'],*(sep*1000).round(2).tolist()])
    if not rows:return None
    result=dict(pad_outer_world_mm=(p*1000).round(2).tolist(),
        columns=['source_call_id','camera','u','v','dx_mm','dy_mm','dz_mm'],rows=rows,
        scope='Last planned IK pose, jaw unchanged vs same-capture visible colour interiors. Signed interval gaps per world axis: positive pads above/beyond, negative below/before, zero overlapping projections only. Hidden surfaces unknown. Not identity, contact or execution.')

    if spans:
        result['axis_overlap_mm'] = dict(rows=lengths,columns=['source_call_id','x','y','z'],
            scope='Intersection length of projected intervals, negative if separated. Estimated before closing. Depth and tracking errors can change overlap. Not contact or clearance.')
    return result

def endpoint(xml,packet,path,pred):
    from r01_shadow import Static
    from r02e_hand import boxes
    import mujoco as mj
    from scipy.spatial.transform import Rotation
    q=np.asarray(path,float)
    if (pred['end'] is None or pred['samples']!=pred['expected'] or q.shape!=(pred['samples'],7)
            or not len(q) or not np.isfinite(q).all() or not np.array_equal(q[0],packet['arm_q'])):
        raise ValueError('path not complete or source differs')
    s=Static(xml)
    s.d.qpos[:7]=q[-1]
    s.d.qpos[7:9]=packet['jaw']
    s.reset(s.d.qpos.copy())
    pos,rot=s.fk(q[-1])
    if (np.linalg.norm(pos-pred['target']['xyz'])>.001 or
            (rot.inv()*Rotation.from_quat(pred['target']['quat'])).magnitude()>.01):
        raise ValueError('path target differs')
    mj.mj_fwdPosition(s.m,s.d)
    return boxes(s.m,s.d)

def matching(result,state,snap):
    return (result.get('status')=='read' and result.get('state_id')==state['id']
            and result.get('measured_sim_s')==state['time']
            and (result.get('query') or {}).get('snapshot_id')==snap
            and 'visible_region' in result)

class PlanRelations:
    """Only append measurements to the original preview receipt. No plan change."""
    def event(self,kind,**data):
        event=super().event(kind,**data)
        if kind in ('sample','research_followup'):
            self._read_regions=[]
        if kind=='receipt' and 'visible_region' in data['result']:
            self._read_regions.append((data['call_id'],data['result']))
        return event

    def feedback(self,cid,result):
        if (result.get('status')=='read' and 'prediction' in result and
                getattr(self,'_read_regions',None) and not self.unknown and
                not self.readonly and not self.log.inflight and not self.diagnostic):
            ref=result['ref']
            state=self.current()
            snap=self.snapshot
            rec=self.plans.get(ref)
            if (rec and snap and rec['snapshot']==snap['snapshot_id']==result['snapshot']
                    and rec['prediction']==result['prediction'] and
                    self.check_binding(rec,state,True)):
                reads=[(key,v) for key,v in self._read_regions if matching(v,state,rec['snapshot'])]
                if reads and rec['prediction']['end'] is not None:
                    try:
                        hand=endpoint(self.arm.run/'actual.xml',self.arm.data,self.paths[ref],rec['prediction'])
                        info=compare(hand,reads,spans=getattr(self,"report_spans",False))
                    except (ValueError,TypeError,KeyError,IndexError) as exc:
                        self.event('plan_relation_missing',ref=ref,reason=type(exc).__name__)
                    else:
                        if info:result=dict(result,visible_pad_intervals=info)
        return super().feedback(cid,result)
