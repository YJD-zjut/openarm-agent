"""Optional read-only comparison. Do not register plans, choose angles or dispatch."""
import math
import time
from scipy.spatial.transform import Rotation
from r01_short import tool
from rua_r05.pose_axes import axes


def orientations(target,angles=None):
    # Full revolution: fingers are not the whole arm. Do not identify opposite rolls.
    if angles is None:
        angles=[i*math.pi/4 for i in range(-3,5)]
    if not isinstance(angles,list) or not angles or any(
            type(t) not in (float,int) or not -math.pi<=t<=math.pi for t in angles):
        raise ValueError('provide nonempty finite relative roll angles within [-pi,pi]')
    base=Rotation.from_quat(target['quat'])
    for angle in angles:
        rotation=base*Rotation.from_rotvec([0,0,angle])
        yield angle,dict(frame='world',xyz_m=list(target['xyz']),
                         orientation=dict(quat_xyzw=rotation.as_quat().tolist()))


class RollOptions:
    roll_comparison_enabled=True
    @property
    def model_tools(self):
        tools=super().model_tools
        if self.diagnostic:return tools
        return tools+[tool('compare_rolls',
            'Optional read-only search around the tool approach axis of a current preview. '
            'Same TCP target position and approach direction, different jaw and palm orientations. '
            'Omit rolls_rad for eight evenly spaced samples around a full turn including the original. '
            'No motion, ranking or plan creation. Use preview_move with chosen args for a new plan.',
            dict(ref=dict(type='string'),rolls_rad=dict(type='array',minItems=1,
                 items=dict(type='number',minimum=-math.pi,maximum=math.pi))),['ref'])]

    def compare_rolls(self,a):
        if (type(a)!=dict or set(a) not in ({'ref'},{'ref','rolls_rad'}) or
            type(a['ref'])!=str or a['ref'] not in self.plans or
            ('rolls_rad' in a and a['rolls_rad'] is None)):
            raise ValueError('invalid comparison request')
        state=self.current()
        rec=self.plans[a['ref']]
        if not (self.snapshot and self.snapshot['snapshot_id']==rec['snapshot']
                and self.check_binding(rec,state,True)):
            raise ValueError('stale preview; compare a current preview')
        target=rec['prediction']['target']
        if self.prepare_motion('move',rec['args'],state)[1]!=target:
            raise ValueError('changed target')
        rows=[]
        start=time.perf_counter()
        for angle,args in orientations(target,a.get('rolls_rad')):
            if 'motion_criteria' in rec['args']:
                args['motion_criteria']=rec['args']['motion_criteria']
            row=dict(roll_rad=angle,args=args)
            rows.append(row)
            try:
                cmd=self.prepare_motion('move',args,state)[1]
            except ValueError as error:
                row['preflight_error']=str(error)
                continue
            if cmd['xyz']!=target['xyz']:raise RuntimeError('position changed')
            pred=self.predict_path(self.arm.run/'actual.xml',self.arm.data,self.arm.data['arm_q'],cmd)
            row.update(sampled_ik_complete=pred['end'] is not None,peak=pred['peak'],
                       jaw_axis_world=axes(cmd)['jaw_axis_world'],
                       aperture_points=(pred.get('aperture') or {}).get('visible_samples'),
                       earlier_peak=(pred.get('prior_depth') or {}).get('peak'))
        return dict(status='read',ref=rec['ref'],snapshot=rec['snapshot'],state=state['id'],
                    seconds=time.perf_counter()-start,comparisons=rows,
                    limits='Sampled IK, visible overlap counts and tip gap points only. Earlier depth can be stale. '
                           'No object identity, clearance, contact, actual path or grasp guarantee. '
                           'No selection, motion or authorization. Original plan unchanged.')

    def actor(self,cid,name,a):
        if name!='compare_rolls' or self.diagnostic:
            return super().actor(cid,name,a)
        if not cid or cid in self.seen or self.unknown or self.log.inflight:
            raise RuntimeError('unconfirmed or duplicate')
        self.seen.add(cid)
        parent=getattr(self,'active_id',None)
        self.event('g2_intent',cid=cid,parent=parent,tool=name,args=a,source=self.source if not parent else 'delegated')
        try:result=self.compare_rolls(a)
        except ValueError as e:result=dict(status='not_started',reason=str(e),dispatched=False)
        self.event('roll_comparison',call_id=cid,result=result)
        self.event('g2_result',cid=cid,parent=parent,status=result['status'],execution=None)
        return self.feedback(cid,result)
