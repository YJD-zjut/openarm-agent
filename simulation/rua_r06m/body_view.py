"""Optional OpenArm research composition. No new actions, goals or default driver."""
import numpy as np
from rua_r04b.anchor import tcp
from .space import AxisSpace
from .cross_view import CrossView
from .visible_change import measure


def local_surface(regions,region_id):
    """Describe only the selected visible patch in the coordinate system at exposure."""
    row=measure(regions,region_id)
    T=tcp(regions.obs)
    v=np.asarray(row['base_m'])-T[:3,3]
    return dict(state_id=row['source']['state_id'],camera=row['source']['camera'],
        captured_sim_s=row['source']['time_s'],region_id=region_id,
        visible_median_base_m=row['base_m'],offset_from_capture_tcp_base_m=v.tolist(),
        offset_from_capture_tcp_local_m=(T[:3,:3].T@v).tolist(),
        tcp_axes_in_base=dict(zip('xyz',T[:3,:3].T.tolist())),
        scope='At exposure only. Visible coordinate median, not object center, grasp point, current pose or motion instruction.')


class BodyView(CrossView,AxisSpace):
    """Attach capture-frame context only on explicit region reads."""
    def region_context(self,regions,region):
        try:
            return dict(capture_relative=local_surface(regions,region))
        except (ValueError,KeyError,TypeError,IndexError):
            return dict(capture_relative=None)
