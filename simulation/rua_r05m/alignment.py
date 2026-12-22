"""Opt-in professional path candidate, preserving all native collision checks."""
from backend import fk, mj, put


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
