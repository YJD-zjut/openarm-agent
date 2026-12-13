"""Deterministic fixtures only. No forced object motion or changed safeguards."""
from timing04 import *
from study import perform


def fixture(
    seed,
    mu=1.0,
    height=0.0,
    mass=0.055,
    mask=False,
    offset=0.0,
    *,
    xy_yaw=(0, -0.12, 0),
    rise=0.063,
    slot=None,
    open_control=False
):
    cfg = dict(
        seed=seed,
        search_seed=3,
        window04=True,
        mass=mass,
        pad_mu=mu,
        occlude_after=mask,
        fixture_height=height,
        offset=offset,
        objects=[[*xy_yaw, "red"]],
        **({"rise": rise, "open_control": open_control} if slot else {}),
    )
    sim = Sim(cfg)
    if slot:
        put(slot / "fixture.json", dict(run=sim.run.name))
    log = dict(observations=[], search=[])

    def snap():
        rec = perform(sim, "get_robot_snapshot", {}, "C", log)
        return rec

    try:
        snap()
        p = sim.prepare_grasp_preview(yaw_start=90)
        sid, u, q, center = sim.plans[p["preview_id"]]
        R = sim.goal_R(q)
        target = pose(center + axes[:, 2] * height + R[:, 0] * offset, R)
        q = sim.planner.ik(target, q)
        if q is None:
            raise ValueError("fixture_ik")
        sim.move(u, 0.044, "fixture_reach")
        snap()
        sim.move(q, 0.044, "fixture_position")
        o = sim.dispatch(
            "execute_robot_action",
            action="gripper",
            gripper_command="open" if open_control else "close",
            assessment=dict(
                holding_state="empty" if open_control else "unknown",
                reason="fixture",
                ready_to_close=not open_control,
                concrete_blockers=[],
            ),
        )
        before = snap()
        if not sim.locked:
            o = sim.dispatch(
                "execute_robot_action",
                after_operation=1,
                action="move_relative",
                frame="base",
                translation_m=[0, 0, rise],
                rotation_vector_rad=[0, 0, 0],
                assessment=dict(holding_state="candidate", reason="fixture"),
            )
        after = snap()
        put(
            sim.run / "pair.json",
            dict(before=before, after=after, observations=log["observations"][-2:]),
        )
        print(
            sim.run.name,
            seed,
            mu,
            height,
            mass,
            offset,
            o["status"],
            o.get("reason"),
            sim.d.body("object0").xpos[2],
            sim.d.qpos[16],
            flush=True,
        )
    except Exception as exc:
        print(sim.run.name, "fixture_error", str(exc), flush=True)
        raise
    finally:
        follow(sim)
        sim.close()
    return sim.run


if __name__ == "__main__":
    for i, args in enumerate(
        [
            {},
            dict(height=0.051),
            dict(mu=0.08, mass=0.18),
            dict(mu=0.01, mass=0.18),
            dict(offset=0.018),
            dict(mask=True),
        ]
    ):
        fixture(900 + i, **args)
