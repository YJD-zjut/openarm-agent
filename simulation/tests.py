from backend import *
from controllers.serial_chain_kinematics import SerialChainKinematics
from evaluate import evaluate


def check():
    m = make({})
    d = mj.MjData(m)
    rng = np.random.default_rng(58)
    result = {}
    for side, offset in [("left", 0), ("right", 9)]:
        idx = slice(offset, offset + 7)
        for name in ["link" + str(i) for i in range(1, 8)] + ["hand", "hand_tcp"]:
            link = "openarm_" + side + "_" + name
            full = SerialChainKinematics.from_urdf_file(URDF, side)
            count = int(name[-1]) if name.startswith("link") else 7
            k = SerialChainKinematics(
                full.robot, full.joint_names[:count], full.base_link, link
            )
            assert [
                m.joint(i).name for i in range(offset, offset + 7)
            ] == full.joint_names
            assert np.allclose(
                m.jnt_range[idx].T, [full.lower_bounds, full.upper_bounds]
            )
            errors = []
            for q in [np.zeros(7), *rng.uniform(*m.jnt_range[idx].T, size=(20, 7))]:
                d.qpos[idx] = q
                mj.mj_forward(m, d)
                b = d.body(link)
                T = k.forward(q[:count])
                errors.append(
                    [
                        np.linalg.norm(T[:3, 3] - b.xpos),
                        Rot.from_matrix(T[:3, :3].T @ b.xmat.reshape(3, 3)).magnitude(),
                    ]
                )
            result[link] = np.max(errors, axis=0).tolist()
    print("FK maximum m,rad", np.max(list(result.values()), axis=0))
    assert np.max(list(result.values())) < 1e-8
    s = Sim()
    try:
        snap = s.get_robot_snapshot()
        for n, key in [("d415", "T_base_d415"), ("d435", "T_tcp_d435")]:
            ref = np.array(cal[key])
            if n == "d435":
                ref = fk(s.d) @ ref
            a = s.camera(n, snap["snapshot_id"])
            rgb, z, T = a["image"], a["depth_m"], np.array(a["T_base_optical"])
            assert (
                np.allclose(T, ref, atol=1e-7)
                and z.shape == (480, 640)
                and rgb.shape == (480, 640, 3)
            )
        item = s.inspect_scene()["d415"]
        error = np.linalg.norm(
            item["top"] - s.d.body("object0").xpos - axes[:, 2] * 0.025
        )
        print("D415 red top error m", error)
        assert error < 0.002
        ass = dict(holding_state="empty", reason="simulation fixture")
        move = dict(
            action="move_relative",
            assessment=ass,
            frame="base",
            translation_m=[3.0, 0, 0],
            rotation_vector_rad=[0] * 3,
        )
        try:
            s.check_motion(**move)
            raise AssertionError("unexpected feasible")
        except ValueError:
            pass
        for frame in ("base", "tcp"):
            for a, w in [
                ([0.004, 0, 0.003], [0] * 3),
                ([0] * 3, [0, 0, 0.04]),
                ([0, -0.003, 0], [0.02, -0.02, 0]),
            ]:
                move.update(frame=frame, translation_m=a, rotation_vector_rad=w)
                s.check_motion(**move)
                o = s.dispatch(
                    "execute_robot_action", after_operation=len(s.ops), **move
                )
                print(frame, o.get("error"), o["status"])
                assert o["status"] == "completed"
        for cmd in ("close", "open", "close", "release"):
            s.get_robot_snapshot()
            o = s.dispatch(
                "execute_robot_action",
                after_operation=len(s.ops),
                action="gripper",
                gripper_command=cmd,
                assessment=dict(ass, ready_to_close=True, concrete_blockers=[]),
            )
            print(cmd, s.d.qpos[16], o["status"])
            assert o["status"] == "completed"
            assert abs(s.d.qpos[16] - (0.012 if cmd == "close" else 0.044)) < 0.001
        try:
            s.camera("d415", snap["snapshot_id"])
            raise AssertionError("stale read")
        except ValueError:
            pass
        try:
            s.dispatch("execute_robot_action", after_operation=1, **move)
            raise AssertionError("stale operation")
        except ValueError:
            pass
        assert len(s.ops) == 10
        put(s.run / "fk.json", result)
    finally:
        s.close()
    print("primitive run", s.run.name)


if __name__ == "__main__":
    check()
