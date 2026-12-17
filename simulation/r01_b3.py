"""[H] R01-B3: stateless reference audit, no env.step or dispatch."""
from pathlib import Path
import hashlib, json, itertools
from unittest.mock import patch
import mujoco as mj
import numpy as np
from scipy.spatial.transform import Rotation as R
from robosuite.controllers import controller_factory, load_controller_config
from robosuite.utils.binding_utils import MjSim
from r01_b2 import paths_of, Static, archived
from r01_b2_control import command
from r01_shadow import samples
from r01_api import resolve
from r01_a11_guard import budget

root = Path("../../R01")


def check(ok):
    if not ok:
        raise ValueError("invalid reference or binding")


def token(version, names, state, path):
    return hashlib.sha256(
        json.dumps(
            [version, names, state.tolist(), path.tolist()], allow_nan=False
        ).encode()
    ).hexdigest()


def reference(key, version, names, state, path, lo, hi):
    check(path.ndim == 2 and path.shape[1] == 7 and len(path) > 1)
    check(np.array_equal(path[0], state[1:8]) and np.all((path >= lo) & (path <= hi)))
    check(token(version, names, state, path) == key)
    return list(samples(path, 0.04))


def backend(sim, kind):
    ids = list(range(7))
    config = load_controller_config(default_controller=kind)
    config.update(
        sim=sim,
        eef_name="gripper0_grip_site",
        joint_indexes=dict(joints=ids, qpos=ids, qvel=ids),
        actuator_range=sim.model.actuator_ctrlrange[:7].T,
        policy_freq=20,
        ndim=7,
    )
    return controller_factory(kind, config)


def evaluate(sim, s, q, goal, kind):
    sim.data.qpos[:7] = q
    sim.data.qvel[:] = 0
    sim.forward()
    ctrl = backend(sim, kind)
    x, r = s.fk(q)
    end = s.fk(goal)
    if kind == "JOINT_POSITION":
        action = (goal - q) / 0.05
        ctrl.set_goal(action)
        gap = ctrl.goal_qpos - goal
        residual = [float(np.linalg.norm(gap))]
    else:
        action = command(x, r, end)[:6]
        ctrl.set_goal(action)
        # Compare world increments, not the orientation of the site vs the hand.
        world = R.from_matrix(ctrl.goal_ori) * R.from_matrix(ctrl.ee_ori_mat).inv()
        residual = [
            1000 * np.linalg.norm(ctrl.goal_pos - end[0]),
            (world * r * end[1].inv()).magnitude(),
        ]
    tau = ctrl.run_controller()
    check(np.isfinite(tau).all() and tau.shape == (7,))
    return dict(
        action=action.tolist(),
        gap=residual,
        torque=tau.tolist(),
        exceeds=bool(np.any(np.abs(tau - ctrl.clip_torques(tau)) > 1e-8)),
    )


def clearance(s, q):
    # Independent static environment check, no online use. Lower bound from
    # separation along environment box axes; zero is inconclusive.
    check(not s.hits(q))
    m, d = s.m, s.d
    gaps = []
    for g in range(m.ngeom):
        if m.geom_bodyid[g] not in s.robot or not (
            m.geom_contype[g] or m.geom_conaffinity[g]
        ):
            continue
        if m.geom_type[g] == 7:
            j = m.geom_dataid[g]
            a = m.mesh_vertadr[j]
            pts = m.mesh_vert[a : a + m.mesh_vertnum[j]]
        else:
            check(m.geom_type[g] == 6)
            pts = np.array(list(itertools.product([-1, 1], repeat=3))) * m.geom_size[g]
        pts = pts @ d.geom_xmat[g].reshape(3, 3).T + d.geom_xpos[g]
        for h in range(m.ngeom):
            if m.geom_bodyid[h] in s.robot or not (
                m.geom_contype[h] or m.geom_conaffinity[h]
            ):
                continue
            local = (pts - d.geom_xpos[h]) @ d.geom_xmat[h].reshape(3, 3)
            if m.geom_type[h] == 0:
                gap = local[:, 2].min()
            else:
                check(m.geom_type[h] == 6)
                gap = (np.maximum(local.min(0), -local.max(0)) - m.geom_size[h]).max()
            gaps.append((float(gap * 1000), g, h))
    return dict(
        all_min=min(gaps),
        moving_min=min(t for t in gaps if m.body_weldid[m.geom_bodyid[t[1]]] != 0),
    )


def main():
    row = json.loads((root / "b1/shadow.json").read_text())["K1-10-32"]
    p, _, states = archived(root, "K1")
    xml = p / "actual.xml"
    s = Static(xml)
    m = s.m
    state = states[9]
    s.reset(state[1 : 1 + m.nq])
    sim = MjSim(m)
    sim.data.qpos[:] = state[1 : 1 + m.nq]
    check(np.array_equal(m.actuator_trnid[:7, 0], np.arange(7)))
    names = [m.joint(i).name for i in range(7)]
    version = hashlib.sha256(xml.read_bytes()).hexdigest()
    check(version == row["xml_sha256"])
    paths = paths_of(row)
    report = {}
    for label in ["direct0", "direct2", "rrt", "[0.0, 0.0, 0.08]"]:
        path = paths[label]
        key = token(version, names, state, path)
        dense = reference(key, version, names, state, path, s.lo, s.hi)
        result = dict(binding=key)
        for method, points in [("nodes", path), ("dense", dense)]:
            for kind in ("JOINT_POSITION", "OSC_POSE"):
                rows = [
                    evaluate(sim, s, a, b, kind) for a, b in zip(points, points[1:])
                ]
                err = np.max([r["gap"] for r in rows], axis=0)
                if method == "dense" and kind == "JOINT_POSITION":
                    check(err[0] < 1e-10)
                print(
                    label,
                    method,
                    kind,
                    len(rows),
                    err,
                    "torque over",
                    sum(r["exceeds"] for r in rows),
                )
                result[method + kind] = rows
        report[label] = result
    # Historical observations are from OSC, not a joint policy rollout.
    observations = states[9:32, 1:8]
    history = []
    for a, b in zip(observations, observations[1:]):
        raw = evaluate(sim, s, a, b, "JOINT_POSITION")
        delta = b - a
        next_q = a + delta / max(1.0, np.linalg.norm(delta) / 0.04)
        local = evaluate(sim, s, a, next_q, "JOINT_POSITION")
        history.append(
            dict(
                max_joint_delta=float(max(abs(delta))),
                goal_gap=raw["gap"][0],
                local_gap=local["gap"][0],
            )
        )
    print(
        "historical OSC pairs only",
        len(history),
        max(h["max_joint_delta"] for h in history),
        sum(h["goal_gap"] > 1e-9 for h in history),
    )
    report["history"] = history
    # Holding the original first reference while measured state lags.
    a, b = list(samples(paths["direct0"], 0.04))[:2]
    lag = a - (b - a)
    check(np.all((lag >= s.lo) & (lag <= s.hi)))
    drift = evaluate(sim, s, lag, b, "JOINT_POSITION")
    print("one interval actual", drift["gap"])
    lag2 = a - 2 * (b - a)
    check(np.all((lag2 >= s.lo) & (lag2 <= s.hi)))
    drift2 = evaluate(sim, s, lag2, b, "JOINT_POSITION")
    report["lag2"] = drift2
    print("two interval actual", drift2["gap"])
    report["lag"] = drift
    print("synthetic one interval lag, rad", drift["gap"])
    for v, n, st, x in [
        ("old", names, state, path),
        (version, names[::-1], state, path),
        (version, names, state + 0.01, path),
        (version, names, state, path[::-1]),
        (version, names, state, path + 1),
    ]:
        try:
            reference(key, v, n, st, x, s.lo, s.hi)
        except ValueError:
            continue
        raise AssertionError("binding")
    print("binding negatives pass")
    # Independently declared diagnostic. Keep existing top-down interface.
    packet = np.load(p / "1.npz")
    cur = dict(
        id="offline10",
        status="confirmed",
        locked=False,  # synthetic input only
        eef=packet["eef"].tolist(),
        base_z=float(packet["base_z"]),
        surface=float(packet["surface"]),
    )
    delta = np.array([0.0, -0.100, 0.0])
    knots = [state[1:8]]
    goals = []
    for ratio in [0.5, 1.0]:
        action = dict(
            frame="world",
            xyz_m=(packet["eef"] + ratio * delta).tolist(),
            yaw_world_rad=0.0,
        )
        cmd = resolve(action, cur, None)
        budget(375, 10 + 54 * len(goals), {k: cmd[k] for k in ("xyz", "quat")})
        u, mm, rad = s.ik(knots[-1], (np.array(cmd["xyz"]), R.from_quat(cmd["quat"])))
        check(np.hypot(mm, 160 * rad) < 0.1)
        knots.append(u)
        goals.append(cmd)
        cur = dict(cur, id="synthetic-mid", eef=cmd["xyz"])
    cases = {}
    for name, ref in [("direct", knots[::2]), ("via", knots)]:
        gaps = [clearance(s, u) for u in samples(ref, 0.005)]
        print(
            name,
            len(gaps),
            min(g["moving_min"] for g in gaps),
            min(g["all_min"] for g in gaps),
        )
        cases[name] = gaps
    report["diagnostic"] = dict(q=np.array(knots).tolist(), goals=goals, cases=cases)
    print(goals)
    for method, ref in [("direct", knots[::2]), ("via", knots)]:
        report["diagnostic"][method] = {
            k: [evaluate(sim, s, a, b, k) for a, b in zip(ref, ref[1:])]
            for k in ("JOINT_POSITION", "OSC_POSE")
        }
    check(sim.data.time == 0)
    (root / "b3/bridge.json").write_text(json.dumps(report, allow_nan=False) + "\n")


if __name__ == "__main__":
    with patch.object(mj, "mj_step", side_effect=AssertionError), patch.object(
        MjSim, "step", side_effect=AssertionError
    ):
        main()
