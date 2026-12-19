"""R01 Panda single-command proposal resolution. No dispatch or simulator access."""
import math
import numpy as np
from scipy.spatial.transform import Rotation
from limits13 import preflight

def vec(x,n):
    if not isinstance(x,(list,tuple)) or len(x)!=n or any(
            type(a) not in (int,float) or not math.isfinite(a) for a in x):
        raise ValueError('invalid_vector')
    return np.array(x,float)

def pose(q):
    q=vec(q,4)
    if abs(np.linalg.norm(q)-1)>1e-6:
        raise ValueError('nonunit_quaternion')
    return Rotation.from_quat(q)

def resolve(action,current,observation=None,*,split_goal=False):
    """Resolve after authorization against last confirmed state, before dispatch."""
    if current.get('status')!='confirmed' or not current.get('id'):
        raise ValueError('unconfirmed_state')
    if current.get('locked') is not False:
        raise ValueError('motion_locked')
    if type(action) is not dict:
        raise ValueError('invalid_action')
    k=action.get('frame')
    required={'frame','xyz_m','yaw_world_rad'}
    if k=='snapshot_tcp':
        required.add('snapshot_id')
    if set(action)!=required or k not in ('world','snapshot_tcp','current_tcp'):
        raise ValueError('invalid_contract')
    y=action['yaw_world_rad']
    if type(y) not in (int,float) or not math.isfinite(y) or abs(y)>math.pi:
        raise ValueError('invalid_yaw')
    ref=current
    if k=='snapshot_tcp':
        if (not observation or not observation.get('snapshot_id') or
                observation['snapshot_id']!=action['snapshot_id'] or
                observation.get('state_id')!=current['id']):
            raise ValueError('stale_snapshot')
        ref=observation
    x=vec(action['xyz_m'],3)
    if k!='world':
        x=vec(ref['eef'],3)+pose(ref['quat']).apply(x)
    if split_goal:
        # Endpoint resolution only. Every real subcommand uses default preflight.
        if not np.isfinite(x).all():raise ValueError('nonfinite goal')
        from limits13 import check
        check(x,current['base_z'],current['surface'],upper=current.get('workspace_upper_z'))
    else:preflight(vec(current['eef'],3),[x],current['base_z'],current['surface'],upper=current.get('workspace_upper_z'))
    # Same top-down convention as the frozen Panda grasp poses.
    q=Rotation.from_euler('ZX',[y,np.pi]).as_quat()
    return dict(state_id=current['id'],snapshot_id=action.get('snapshot_id'),
                frame=k,xyz=x.tolist(),quat=q.tolist())

def grip_command(command):
    if command not in ('open','close'):
        raise ValueError('unsupported_gripper_command')
    return -1 if command=='open' else 1
