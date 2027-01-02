"""Explicit alternatives for predicted wrist crops on the local OpenArm.

Reuses the fitted grasp, original view-height family, physical sweep, FK,
and native single-use dispatch. No target selection or implicit camera move.
"""
from copy import deepcopy
import numpy as np
from backend import uid
from plan import fk,mj
from rua_r08m.foundation.native import query_state
from .entry import empty,_OMITTED
from .field import margins,survey,fit


def option(s,row,source,items):
    key=row['preview_id']
    sid,u,q,center,*via=s.plans[key]
    if (s.previews[key]!=source or source[0]!=sid or key in s.view_plans
            or row.get('extra_inspection_move') is not False):
        return
    # Keep the very same approach, grip, destination, and any validated
    # entry via points. Camera IK is solved from the approach, not the live arm.
    R=s.goal_R(q).copy()
    winner,checks=survey(s,items,center,R,u,q,verify_fk=True)
    if winner is None:
        # Existing F249 camera translation if height alone is insufficient.
        winner,lateral=fit(s,items,center,R,u,q)
        checks+=lateral
    if winner is not None:
        return winner[0],winner[1],checks


def offer(s,result,source):
    if not empty(s):return result
    sid,camera,index=source
    s.current(sid)
    before=query_state(s)
    additions=[]
    review=getattr(s,'review',None)
    choices=(review['plans'] if review and review['snapshot']==sid else {})
    for row in result['options']:
        px=row.get('projected_border_px')
        if px is None or not np.isfinite(px) or px>=0 or row.get('extra_inspection_move'):
            continue
        original=row['preview_id']
        items=[s.views[camera][index]]
        recovery=choices.get(original)
        if recovery:items+=recovery['options']
        try:
            proposal=option(s,row,source,items)
        except (ValueError,FloatingPointError,np.linalg.LinAlgError):
            proposal=None
        if not proposal:continue
        record,v,checks=proposal
        route=None
        if len(s.plans[original])==5:
            routed=[r['entry_search'] for r in s.candidates if r.get('snapshot_id')==sid
                    and isinstance(r.get('entry_search'),dict)
                    and r['entry_search'].get('preview_id')==original]
            if (len(routed)!=1 or 'inspection_preview_id' in routed[0]
                    or not np.array_equal(routed[0]['path'],s.plans[original][4])):
                continue
            route=routed[0]
        key=uid()
        if (key in s.previews or key in s.plans or key in s.view_plans
                or any(a[0]['preview_id']==key for a in additions)):
            raise RuntimeError('ambiguous inspection ticket')
        alt=dict(row,preview_id=key,inspection_for=original,extra_inspection_move=True,
                 inspection_rise_mm=round(record['rise']*1000,1),
                 inspection_from_approach_rad=round(float(np.linalg.norm(v-s.plans[original][1])),5),
                 projected_border_px=round(record['fk_px'][0],2))
        if record.get('shift_mm') is not None:
            alt['inspection_offset_table_mm']=[round(x,3) for x in record['shift_mm']]
        extra=None
        if recovery:
            base=s.plans[original][1]
            d=s.planner.test
            d.qpos[9:16]=base
            mj.mj_kinematics(s.m,d)
            extra=deepcopy(recovery)
            extra['fit']=dict(previous_px=margins(s,items,fk(d)),probes=checks,
                              selected=record,view_q=v.tolist())
            alt['combined_border_px']=round(min(record['fk_px']),2)
        additions.append((alt,v.copy(),extra,route))
    if query_state(s)!=before or not empty(s):
        raise RuntimeError('inspection search changed live state')
    s.current(sid)
    if not additions:
        return result
    for alt,v,extra,route in additions:
        key=alt['preview_id']
        s.plans[key]=deepcopy(s.plans[alt['inspection_for']])
        s.previews[key]=source
        s.view_plans[key]=v
        if extra is not None:
            choices[key]=extra
        if route is not None:
            route['inspection_preview_id']=key
    return dict(result,options=result['options']+[a[0] for a in additions])


def order(result):
    """Put a predicted complete view beside its own cropped counterpart.

    Preserve the source ranking across different grasps and the full set
    of IDs. No automatic substitution at execution or camera side effect.
    """
    rows=result['options']
    paired={}
    sources={r['preview_id']:r for r in rows if 'inspection_for' not in r}
    for item in rows:
        match=item.get('inspection_for')
        if not match:continue
        prior=sources.get(match)
        if (not prior or match in paired or prior.get('extra_inspection_move') is not False
                or item.get('extra_inspection_move') is not True
                or item.get('nominal_transport')!=prior.get('nominal_transport')
                or item.get('yaw_deg')!=prior.get('yaw_deg')
                or not prior['projected_border_px']<0<=item['projected_border_px']
                or item.get('combined_border_px',0)<0):
            return result
        paired[match]=item
    if not paired:return result
    ordered=[]
    for x in rows:
        if 'inspection_for' in x:continue
        if x['preview_id'] in paired:
            ordered.append(paired[x['preview_id']])
        ordered.append(x)
    if len(ordered)!=len(rows):return result
    return dict(result,options=ordered)


def bind(build):
    class Inspection(build.sim_class):
        def preview(self,snapshot_id,view,index,destination=None,fit_wrist=_OMITTED):
            if fit_wrist is not _OMITTED:
                return super().preview(snapshot_id,view,index,destination,fit_wrist=fit_wrist)
            result=super().preview(snapshot_id,view,index,destination)
            return order(offer(self,result,(snapshot_id,view,index)))
    class Pilot(build):
        sim_class=Inspection
        def setup(self):
            setup=super().setup()
            method,=[t['function'] for t in self.methods if t['function']['name']=='prepare_grasp_preview']
            method['parameters']['properties']['fit_wrist']['description']=(
                'true 请求取景规划，false 关闭。省略时保留原候选及补充角度取景；'
                '预计裁切时还可能返回带 inspection_for 的另一个 preview_id。'
                '该预览沿用所指原抓姿与进场，另有取景运动。只执行你选择的预览。')
            return setup
    return Pilot
