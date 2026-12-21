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
            result=super().preview(snapshot_id,view,index,destination)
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
        f['description']+=' projected_border_px是腕相机预计边缘余量，负值表示可能裁切；不保证可见或获准接触。'
        return cfg,tools,prompt,budget
