"""Optional wrist resolution of a previously occluded surface, in local simulation."""
from copy import deepcopy
import numpy as np
from model import axes
from rua_g.geometry import patch_width
from .entry import empty
from .occlusion import hypotheses
from .target_track import ASSOCIATION_M


def unique_match(options,wrist):
    """Same strict centre and span residuals as general09, plus height and uniqueness."""
    pairs=[(i,j) for i,v in enumerate(options) for j,w in enumerate(wrist)
           if (not w['edge'] and abs(v['height']-w['height'])<ASSOCIATION_M
               and np.linalg.norm(np.subtract(v['top'],w['top']))<ASSOCIATION_M
               and np.max(abs(np.sort(v['span'])-np.sort(w['span'])))<ASSOCIATION_M)]
    return pairs[0] if len(pairs)==1 else None


class WristRecovery:
    fit_all=False
    interrupted=None
    review=None
    reviewing=None

    def remember_interruption(self,sensor,op):
        if (not self.shadow and sensor.last and sensor.last['status']=='invalidated'
                and op.get('partial') and not op.get('halted') and not op.get('execution_unknown')):
            self.interrupted=dict(attempt=op['attempt_id'],source=sensor.source,index=sensor.index,
                         at=sensor.last['sim_s'],prior=deepcopy(sensor.item),std=sensor.anchor.color_std.copy())

    def preview(self,*args,**kw):
        result=super().preview(*args,**kw)
        prior=self.interrupted
        if (not prior or not self.ops or self.ops[-1]['attempt_id']!=prior['attempt']
                or self.ops[-1].get('reason')!='visual_target_changed'
                or not empty(self) or self.snap==prior['source'] or self.d.time<=prior['at']):
            return result
        sources={self.previews[row['preview_id']] for row in result['options']}
        if len(sources)!=1:
            return result
        sid,cam,index=sources.pop()
        if sid!=self.snap or cam!='d415':
            return result
        self.current(sid)
        options,details=hypotheses(prior['prior'],prior['std'],self.frames[cam],self.views[cam],index)
        if options:
            if self.review is None or self.review['snapshot']!=sid:
                self.review=dict(snapshot=sid,plans={})
            result['wrist_review']=dict(possible_extensions=len(options),
                condition='Shortened surface. Only a unique new wrist match can adjust the approach. '
                          'track_target=false disables this correction.')
            for row in result['options']:
                self.review['plans'][row['preview_id']]=dict(source=prior['source'],index=prior['index'],
                    stopped=prior['attempt'],partial=sid,selected=index,options=options,regions=details)
                fit=kw.get('fit_wrist',args[4] if len(args)>4 else None)
                if self.fit_all and (fit is True or fit is None and row.get('orientation_source')==
                                      'supplemental_projected_width'):
                    self.fit_possible_views(row,[self.views[cam][index],*options])
        return result

    def fit_possible_views(self,row,items):
        from plan import mj,fk
        from .field import fit,margins
        from rua_r08m.foundation.native import query_state
        key=row['preview_id']
        sid,u,q,center=self.plans[key][:4]
        self.current(sid)
        state=query_state(self)
        old=self.view_plans.get(key,u)
        d=self.planner.test
        d.qpos[9:16]=old
        mj.mj_kinematics(self.m,d)
        before=margins(self,items,fk(d))
        if min(before)>=9:
            return
        winner,checks=fit(self,items,center,self.goal_R(q),u,q)
        if query_state(self)!=state or not empty(self):
            raise RuntimeError('active view search mutated body')
        self.current(sid)
        if winner is None:
            return
        record,v=winner
        self.view_plans[key]=v
        self.review['plans'][key]['fit']=dict(previous_px=before,probes=checks,
                                              selected=record,view_q=v.tolist())
        row.update(extra_inspection_move=True,projected_border_px=round(record['fk_px'][0],2),
                   inspection_offset_table_mm=[round(x,3) for x in record['shift_mm']],
                   combined_border_px=round(min(record['fk_px']),2))

    def dispatch(self,tool,**args):
        key=args.get('preview_id')
        review=self.review
        self.reviewing=None
        if (tool=='execute_grasp_attempt' and args.get('track_target',True) is True and
                review and review['snapshot']==self.snap and key in review['plans'] and
                self.ops and self.ops[-1]['attempt_id']==review['plans'][key]['stopped'] and
                key in self.previews and empty(self)):
            self.reviewing=deepcopy(review['plans'][key])
        try:
            return super().dispatch(tool,**args)
        finally:
            self.reviewing=None
            if self.review and self.review['snapshot']!=self.snap:
                self.review=None
            if self.interrupted and self.ops and self.interrupted['attempt']!=self.ops[-1]['attempt_id']:
                self.interrupted=None

    def inspect_scene(self):
        original=super().inspect_scene()
        r=self.reviewing
        if (not r or original.get('d435') or not self.sensor or self.shadow or self.rebinding
                or not self.active or self.active[1] is not None or self.snap==r['partial']
                or self.sensor.source!=r['partial'] or self.sensor.index!=r['selected']
                or self.sensor.channel.has_pending() or not empty(self) or 'wrist' in r):
            return original
        # The base camera chain populates self.views from the new capture
        # before it independently checks both cameras for object ownership.
        r['wrist']=self.snap
        pair=unique_match(r['options'],self.views['d435'])
        r['pair']=list(pair) if pair is not None else None
        self.ops[-1]['wrist_review']=r
        if pair is None:
            return original
        i,j=pair
        self.focus=r['options'][i]
        matched=super().inspect_scene()
        if matched['d435']!=self.views['d435'][j]:
            raise ValueError('ambiguous_wrist_surface')
        return matched

    def inspected_reference(self,center,item,q,sid):
        r=self.reviewing
        if not r or not r.get('pair'):
            return center
        self.current(sid)
        i,j=r['pair']
        if (sid!=r['wrist'] or self.focus!=r['options'][i] or item!=self.views['d435'][j] or
                not self.active or self.active[1] is None or self.rebinding or not empty(self)
                or self.sensor.channel.has_pending() or not np.array_equal(self.active[1],
                    self.association_center(item))):
            raise ValueError('stale_wrist_review')
        width=patch_width(item,self.goal_R(q)[:,1])
        reference=np.array(self.focus['top'])-axes[:,2]*getattr(self,'insertion',.010)
        r.update(projected_m=width,original_tcp=center.tolist(),reference_tcp=reference.tolist())
        if not .036<=width<=.078:
            raise ValueError('reacquired_span_outside_preview')
        self.control_event('occlusion_match',attempt=self.ops[-1]['attempt_id'],review=deepcopy(r))
        return reference

    def tracked_lift(self,u,q2,goal,sid):
        if self.reviewing and 'reference_tcp' in self.reviewing:
            return self.aligned_lift(u,q2,goal,sid)
        return super().tracked_lift(u,q2,goal,sid)
