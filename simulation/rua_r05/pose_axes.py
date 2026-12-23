"""Read-only frame annotations on a requested Panda preview. No candidate selection."""
from scipy.spatial.transform import Rotation


def axes(target):
    matrix=Rotation.from_quat(target['quat']).as_matrix()
    return dict(approach_world=matrix[:,2].tolist(),jaw_axis_world=matrix[:,1].tolist(),
                scope='Requested TCP +Z and finger separation axis (+Y, sign interchangeable). '
                      'Changing height alone preserves these axes at fixed orientation. '
                      'You can compare your own positions and orientations using preview_move. '
                      'Neither axis predicts the actual path or a grasp.')


class PoseAxes:
    def predict_path(self,xml,p,q,goal):
        out=super().predict_path(xml,p,q,goal)
        out['goal_axes']=axes(out['target'])
        return out
