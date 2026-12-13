"""Joint-space option for free-space transfers. Explicit waypoints, no execution."""
import time
import numpy as np


def connect(planner, d, a, b, seconds=1):
    start = time.perf_counter()

    def result(status, path=()):
        return dict(
            status=status,
            seconds=time.perf_counter() - start,
            path=[list(map(float, q)) for q in path],
        )

    lo, hi = planner.m.jnt_range[9:16].T

    def valid(q):
        if not np.all((lo <= q) & (q <= hi)) or planner.check(d, [q, q]):
            return False
        if planner.payload:
            from plan import fk
            return bool(fk(planner.test)[2,2] < -.94)
        return True

    if not valid(a) or not valid(b):
        return result("invalid_endpoint")
    if not planner.check(d, [a, b]):
        return result("direct", [a, b])
    from ompl import base as ob, geometric as og

    space = ob.RealVectorStateSpace(7)
    bounds = ob.RealVectorBounds(7)
    for i in range(7):
        bounds.setLow(i, float(lo[i]))
        bounds.setHigh(i, float(hi[i]))
    space.setBounds(bounds)
    ss = og.SimpleSetup(space)

    def arr(s):
        return np.array([s[i] for i in range(7)])

    ss.setStateValidityChecker(lambda s: bool(valid(arr(s))))
    si = ss.getSpaceInformation()
    si.setStateValidityCheckingResolution(0.012 / space.getMaximumExtent())
    nodes = []
    for q in (a, b):
        u = space.allocState()
        for i in range(7):
            u[i] = float(q[i])
        nodes.append(u)
    ss.setStartAndGoalStates(*nodes)
    algorithm = og.RRTConnect(si)
    if planner.payload:
        algorithm.setRange(.14)
    ss.setPlanner(algorithm)
    ss.solve(float(seconds))
    if not ss.haveExactSolutionPath():
        return result("bounded_path_failure")
    path = [arr(u) for u in ss.getSolutionPath().getStates()]
    if (
        not np.allclose(path[0], a)
        or not np.allclose(path[-1], b)
        or planner.check(d, path)
    ):
        return result("recheck_failed")
    return result("detour", path)
