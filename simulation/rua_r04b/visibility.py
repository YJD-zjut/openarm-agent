"""Isolated candidate. Restore the existing predicted-view inspection as an explicit option."""
import numpy as np
from backend import fk, mj
from general09 import Monitor
from rua_r04.autonomous_stream import Event

class ViewBody(Event):
    def preview(self,snapshot_id,view,index,destination=None,fit_wrist=False):
        if type(fit_wrist) is not bool:
            raise ValueError('fit_wrist_boolean')
        if not hasattr(self,'monitor'):
            self.monitor=Monitor()
        old=self.cfg
        try:
            if fit_wrist:
                self.cfg=dict(old,predict09=True,learn09=False)
            offset = len(self.candidates) if hasattr(self, 'candidates') else None
            try:
                result=super().preview(snapshot_id,view,index,destination)
            except ValueError as error:
                if str(error) != 'candidate_search_exhausted' or offset is None:
                    raise
                # Same per-call stage accounting as unified10.preview10. Do not
                # infer a budget cutoff from count, or publish seeds/contact IDs.
                from collections import Counter
                rows = self.candidates[offset:]
                stages = {'contact_ik', 'approach_ik', 'inspection_ik', 'collision'}
                if not rows or not all(
                    isinstance(row, dict) and row.get('snapshot_id') == snapshot_id
                    and row.get('stage') in stages and row.get('rejected')
                    for row in rows
                ):
                    raise
                return dict(
                    error=str(error), executed=False, options=[],
                    checked=dict(Counter(row['stage'] for row in rows)),
                    search_evidence=dict(
                        snapshot_id=snapshot_id, input_camera=view,
                        input_surface_index=index, attempts=len(rows),
                        scope='Local preview search only. Collision means predicted, '
                              'not observed. Global feasibility and cutoff cause unknown.'))
        finally:
            self.cfg=old
        scratch=mj.MjData(self.m)
        scratch.qpos[:]=self.d.qpos
        for row in result['options']:
            key=row['preview_id']
            q=self.view_plans.get(key,self.plans[key][1])
            scratch.qpos[9:16]=q
            mj.mj_forward(self.m,scratch)
            row['extra_inspection_move']=key in self.view_plans
            row['projection_source'] = dict(
                kind='model_projection_not_observation',
                camera='d435', mount='right_wrist',
                input_snapshot_id=snapshot_id, input_camera=view,
                input_surface_index=index,
                pose='extra_inspection' if key in self.view_plans else 'nominal_preview',
                right_arm_q_rad=np.asarray(q).tolist(),
                scope='Candidate pose only. No captured pixels or visibility guarantee.')

            try:
                uv=self.projection(self.views[view][index],fk(scratch))
                row['projected_border_px']=round(float(min(uv.min(),([640,480]-uv).min())),2)
            except ValueError:
                row['projected_border_px']=None
        return result

class ViewChoice:
    sim_class=ViewBody
    def setup(self):
        cfg,tools,prompt,budget=super().setup()
        f,=[x['function'] for x in tools if x['function']['name']=='prepare_grasp_preview']
        f['parameters']['properties']['fit_wrist']=dict(type='boolean',description=
            '可选。在现有接近点和接触点之间试算额外腕部取景位，执行对应preview时包含该运动。默认false。')
        f['description']+=' projected_border_px 是候选姿态下 D435 右腕相机的投影预测，不是实拍。负值表示可能裁切，正值也不保证完整可见。投影不授权接触。'
        return cfg,tools,prompt,budget
