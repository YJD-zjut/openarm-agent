"""Seven-axis simulation adapter. KDL provides proposals only. No changes to guards."""
import ctypes as C
import hashlib
import json
import os
from pathlib import Path
import subprocess
from functools import lru_cache
from time import perf_counter
import numpy as np
from scipy.spatial.transform import Rotation
from scipy.stats import qmc
from plan import fk, mj

PTR = C.POINTER(C.c_double)
ARRAY = np.ctypeslib.ndpointer(dtype=np.float64, flags="C_CONTIGUOUS")
VALID = C.CFUNCTYPE(C.c_int, PTR)
POINT = C.CFUNCTYPE(None, PTR)


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


@lru_cache(maxsize=1)
def library():
    # Jobs have distinct, private, durable output directories. Build once in
    # preflight, never on a control tick. No install or ROS network.
    p = Path(os.environ["R04_OUTPUT"])
    src = Path(__file__).with_name("upstream.cpp")
    target = p / "kinematics.so"
    from .deps import prefix, version
    root=prefix()
    path=str(root/'lib/x86_64-linux-gnu')
    versions=subprocess.check_output(["dpkg-query","-W","liborocos-kdl-dev"],text=True)+version("ros-humble-ompl")+"\n"
    cmd = ["/usr/bin/g++", "-std=c++17", "-O2", "-fPIC", "-shared", str(src),
           "-I/usr/include/eigen3", "-I"+str(root/"include/ompl-1.7"), "-L"+path,
           "-Wl,-rpath,"+path, "-lompl", "-lorocos-kdl", "-o", str(target)]
    if target.exists():
        raise FileExistsError(target)
    subprocess.run(cmd, check=True)
    with (p/"components.json").open("x") as f:
        json.dump(dict(command=cmd, source=sha(src), binary=sha(target), packages=versions), f)
    lib = C.CDLL(str(target))
    lib.solve7.argtypes = [ARRAY]*4 + [C.c_int, ARRAY, ARRAY, C.POINTER(C.c_int)]
    lib.connect7.argtypes = [ARRAY]*3 + [C.c_double, VALID, POINT, C.c_uint]
    return lib


def check_q(x):
    x = np.ascontiguousarray(x, dtype=np.float64)
    if x.shape != (7,) or not np.isfinite(x).all():
        raise ValueError("expected finite seven-axis configuration")
    return x


class Chain:
    def __init__(self, m):
        self.lib = library()
        self.m, self.d = m, mj.MjData(m)
        if not np.all(m.jnt_type[9:16] == mj.mjtJoint.mjJNT_HINGE):
            raise ValueError("not the expected seven revolutes")
        self.bounds = np.ascontiguousarray(m.jnt_range[9:16], dtype=np.float64)
        self.home = self.pose(np.zeros(7))
        self.axes = np.ascontiguousarray(np.c_[self.d.xanchor[9:16], self.d.xaxis[9:16]])
        self.fk_diff = 0.

    def pose(self, q):
        self.d.qpos[9:16] = q
        mj.mj_kinematics(self.m, self.d)
        return np.ascontiguousarray(fk(self.d), dtype=np.float64)

    def solutions(self, goal, initial, *, seed=3, power=4):
        """Ordered proposal sample, never a claim of unreachability."""
        lo, hi = self.bounds.T
        if np.any(hi-lo > 2*np.pi+1e-12):
            raise ValueError("requires enumeration of multi-turn states")
        initial = check_q(initial)
        goal = np.ascontiguousarray(goal, dtype=np.float64)
        if goal.shape != (4,4) or not np.isfinite(goal).all():
            raise ValueError("invalid pose")
        bank = qmc.Sobol(7, seed=seed).random_base2(power)
        seeds = np.ascontiguousarray(np.vstack((initial, lo+bank*(hi-lo))))
        qsol = np.full_like(seeds, np.nan)
        poses = np.zeros((len(seeds),3,4))
        info = np.zeros(len(seeds), np.int32)
        if self.lib.solve7(self.axes, self.home, goal, seeds, len(seeds), poses, qsol,
                           info.ctypes.data_as(C.POINTER(C.c_int))):
            raise RuntimeError("KDL failed")
        for pose, q in zip(poses, seeds, strict=True):
            difference = float(np.max(abs(self.pose(q)[:3]-pose)))
            if not np.isfinite(difference) or difference > 1e-9:
                raise ValueError(f"body FK disagrees with KDL: {difference}")
            self.fk_diff = max(self.fk_diff, difference)
        out = []
        for i, q in enumerate(qsol):
            if not np.isfinite(q).all():
                continue
            q = q-2*np.pi*np.rint((q-(lo+hi)/2)/(2*np.pi))
            if (q<lo).any() or (q>hi).any():
                continue
            # Independently enforce original plan.Planner.ik's full-pose contract.
            actual = self.pose(q)
            delta = actual[:3,3] - goal[:3,3]
            angle = Rotation.from_matrix(actual[:3,:3] @ goal[:3,:3].T).magnitude()
            error = float(np.hypot(np.linalg.norm(delta), .16*angle))
            if error < .0001:
                out.append(dict(q=q.tolist(), seed=i, status=int(info[i]), error=error,
                                cost=float(np.max(abs(q-initial)))))
        return sorted(out, key=lambda x:x["cost"])


def connect(planner, data, a, b, *, seconds=2., seed=3):
    """motion10 loaded-transfer checks with the installed C++ OMPL binding."""
    lib = library()
    t = perf_counter()
    limits = np.ascontiguousarray(planner.m.jnt_range[9:16], dtype=np.float64)
    lo, hi = limits.T
    if limits.shape != (7,2) or not np.isfinite(limits).all():
        raise ValueError("invalid bounds")
    a, b = check_q(a), check_q(b)
    points, errors = [], []
    calls = 0

    def valid(q):
        nonlocal calls
        calls += 1
        return bool(np.isfinite(q).all() and (lo<=q).all() and (q<=hi).all()
                    and not planner.check(data,[q,q])
                    and (not planner.payload or fk(planner.test)[2,2]<-.94))

    @VALID
    def check(ptr):
        try:
            return int(not errors and valid(np.ctypeslib.as_array(ptr,shape=(7,)).copy()))
        except BaseException as exc:
            errors.append(exc)
            return 0

    @POINT
    def collect(ptr):
        try:
            points.append(check_q(np.ctypeslib.as_array(ptr,shape=(7,))).copy())
        except BaseException as exc:
            errors.append(exc)

    def result(status, path=()):
        return dict(status=status, seconds=perf_counter()-t, checked=calls,
                    path=[p.tolist() for p in path])

    if not valid(a) or not valid(b):
        return result("invalid_endpoint")
    code = lib.connect7(limits, a, b, seconds, check, collect, seed)
    if errors:
        raise errors[0]
    if code<0:
        raise RuntimeError("OMPL failure")
    if not code or len(points)<2:
        return result("bounded_path_failure")
    if not np.array_equal(points[0],a) or not np.array_equal(points[-1],b):
        return result("wrong_endpoint")
    if not all(map(valid,points)) or planner.check(data,points):
        return result("route_recheck_failed")
    return result("ompl_exact",points)
