"""Compose optional research treatments behind the Scientist-owned native entry."""
from .pilot import NativeMotion, Routed, Body
from .retime import Smooth


class EncoderBody(NativeMotion,Routed,Smooth):
    """Same planner, permission and stop checks. No contact-derived pacing."""


def configure(base, *, lowering='original', observations='midpoint', feedback=None, history=None):
    if lowering not in ('original','encoder-ruckig') or observations not in ('midpoint','stream'):
        raise ValueError('unregistered profile')
    if lowering=='encoder-ruckig' and base.sim_class is not Body:
        raise ValueError('do not replace a custom simulation fixture')

    class Configured(base):
        sim_class=EncoderBody if lowering=='encoder-ruckig' else base.sim_class
        streamed=observations=='stream'
        initial_feedback=feedback or base.initial_feedback
        initial_context=history or base.initial_context

        def setup(self):
            cfg,t,task,limit=super().setup()
            for item in t:
                f=item['function']
                if f['name']=='feedback_settings':
                    f['parameters']['properties']['history']['enum'].append('compact')
                    f['description']+=' compact 按索引缩写历史回执，full_receipt 可回读。'
                if self.streamed and f['name']=='review_feedback':
                    f['description']+=' 运动期额外的 sequence 索引是 d415 单图。'
            return cfg,t,task,limit

    if observations=='stream':
        Configured.system=(Configured.system+
            ' 运动反馈另按仿真相机时钟采样，sequence 是历史 d415 索引，不是动作权限。'
            '静态投影测量不跟踪物体，遮挡、光照、手和物体运动都可能导致变化。'
            'from_origin 是相对本会话初始编码器 FK 的 Base 位移，不是相对最近动作。')
    return Configured
