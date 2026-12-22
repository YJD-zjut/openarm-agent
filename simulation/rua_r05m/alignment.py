"""Opt-in professional path candidate, preserving all native collision checks."""
from backend import fk, mj, put
import numpy as np
from plan import Rot


class LocalAlignmentIK:
    """Same TCP endpoint/native controller, IK seeded by current measurements."""
    def move(self,q,f,label):
        if label=='alignment':
            if self.planner.allowed or self.planner.payload or self.locked:
                raise ValueError('alignment_state')
            current=self.d.qpos[9:16].copy()
            scratch=self.planner.test
            scratch.qpos[:]=self.d.qpos
            scratch.qpos[9:16]=q
            mj.mj_kinematics(self.m,scratch)
            goal=fk(scratch).copy()
            local=self.planner.ik(goal,current)
            if local is None:
                raise ValueError('local_alignment_ik')
            if self.planner.check(self.d,[current,local]):
                raise ValueError('local_alignment_collision')
            put(self.run/'local-alignment-ik.json',dict(
                goal_tcp=goal.tolist(),actual_seed=current.tolist(),
                original_joint_goal=q.tolist(),local_joint_goal=local.tolist(),
                permission_changed=False,controller_changed=False,
                semantics='Same native IK and TCP goal, current measured joints as initial solution estimate.'))
            q=local
        return super().move(q,f,label)


class CartesianAlignment:
    def move(self, q, f, label):
        if label == 'alignment':
            if self.planner.allowed or self.planner.payload or self.locked:
                raise ValueError('alignment_state')
            start = fk(self.d).copy()
            scratch = self.planner.test
            scratch.qpos[:] = self.d.qpos
            scratch.qpos[9:16] = q
            mj.mj_kinematics(self.m, scratch)
            goal = fk(scratch).copy()
            if goal[2, 3] >= start[2, 3]:
                raise ValueError('alignment_candidate_requires_descent')
            # Reuse CartesianExit's native waypoint/IK delegation pattern.
            # Align XY/attitude at the existing approach height, then descend.
            via = goal.copy()
            via[2, 3] = start[2, 3]
            qa = self.d.qpos[9:16].copy()
            middle = self.planner.ik(via, qa)
            if middle is None or self.planner.check(self.d, [qa, middle, q]):
                raise ValueError('alignment_waypoint_unavailable')
            put(self.run / ('alignment-waypoint-' + str(len(self.stages)) + '.json'),
                dict(start=start.tolist(), via=via.tolist(), goal=goal.tolist(),
                     permission_changed=False, source='existing native IK and collision planner'))
            super().move(middle, f, 'alignment_horizontal')
        return super().move(q, f, label)


class CartesianDescent:
    """Opt-in native-IK discretization; 5mm is mesh resolution, not permission."""
    def move(self, q, f, label):
        if label != 'alignment':
            return super().move(q, f, label)
        if self.planner.allowed or self.planner.payload or self.locked:
            raise ValueError('alignment_state')
        start = fk(self.d).copy()
        scratch = self.planner.test
        scratch.qpos[:] = self.d.qpos
        scratch.qpos[9:16] = q
        mj.mj_kinematics(self.m, scratch)
        goal = fk(scratch).copy()
        rotation = Rot.from_matrix(start[:3,:3].T @ goal[:3,:3]).as_rotvec()
        count = max(1, int(np.ceil(np.linalg.norm(goal[:3,3]-start[:3,3])/.005)))
        joints = [self.d.qpos[9:16].copy()]
        for fraction in np.linspace(0., 1., count+1)[1:]:
            target = start.copy()
            target[:3,3] += fraction*(goal[:3,3]-start[:3,3])
            target[:3,:3] = start[:3,:3] @ Rot.from_rotvec(fraction*rotation).as_matrix()
            solved = self.planner.ik(target, joints[-1])
            if solved is None:
                raise ValueError('cartesian_alignment_ik')
            joints.append(solved)
        if self.planner.check(self.d,joints):
            raise ValueError('cartesian_alignment_collision')
        put(self.run/'cartesian-alignment.json',dict(
            mesh_translation_m=.005, start=start.tolist(),goal=goal.tolist(),
            joint_path=[x.tolist() for x in joints],permission_changed=False,
            meaning='Native IK and original per-segment collision/execution checks; no promise of exact physical tracking.'))
        for solved in joints[1:]:
            super().move(solved,f,'alignment_slice')
