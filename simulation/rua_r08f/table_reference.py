"""Optional same-desk lowering for independent gripper close in isolated OpenArm.

No contact, object, task or simulated load as input. The old preview-based path
still chooses its own height. Calibrated support and fixed grip are hypotheses.
"""
import numpy as np
from model import axes
from plan import fk
from rua_r08m.foundation.plane import offset


class IndependentPlane:
    _individual=False

    def dispatch(self,tool,**args):
        independent=(tool=='execute_robot_action' and args.get('action')=='gripper'
                     and args.get('gripper_command')=='close')
        self._individual=independent
        try:
            return super().dispatch(tool,**args)
        finally:
            self._individual=False

    def move(self,q,f,label):
        separate=label=='close' and self._individual
        # Entered the actual close, not merely a rejected request. A prior
        # preview's height cannot be associated with this independent grasp.
        if separate:
            vars(self).pop('grasp_height',None)
            self._desk_reference=None
        result=super().move(q,f,label)
        if separate:
            T=fk(self.d)
            h=offset(T)
            old=self.stages[-1]['plane_reference']
            assert old['observed_height_m'] is None and not old['applied']
            assert np.isclose(h,old['estimated_offset_m'])
            # Same orientation envelope as Sim.place. Preserve the existing
            # transport08 upper waypoint, raising its reference only when the
            # measured lower waypoint would lie above the old reference.
            if np.dot(T[:3,2],axes[:,2])<=-.999 and h>0:
                self.grasp_height=max(.05,h)
                self.lower_tcp_above_table=h
                self._desk_reference=dict(sim_s=float(self.d.time),reference_m=h,
                    carry_reference_m=self.grasp_height,source='Independent close FK above calibrated table. '
                    'Same support, no-slip assumption. Neither object height nor evidence of support.')
                old.update(applied=True,individual=self._desk_reference)
        elif label in ('open','release'):
            if getattr(self,'_desk_reference',None):
                vars(self).pop('grasp_height',None)
            self._desk_reference=None
        elif label=='close':
            self._desk_reference=None
        return result
