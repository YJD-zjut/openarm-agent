from study import *
from evaluate import evaluate
from plan import collisions


def test():
    s = Sim(dict(zone=[0.30, -0.09]))
    print(s.run, flush=True)
    try:
        s.get_robot_snapshot()
        try:
            s.prepare_grasp_preview(1)
        except ValueError:
            pass
        assert len(s.candidates) == 1
        old = s.prepare_grasp_preview()
        s.get_robot_snapshot()
        assert old["preview_id"] not in s.plans
        p = s.prepare_grasp_preview()
        op = s.dispatch("execute_grasp_attempt", preview_id=p["preview_id"])
        assert op["status"] == "completed", op.get("reason")
        assert collisions(s.m, s.d, "block1") and not collisions(s.m, s.d, "block0")
        s.get_robot_snapshot()
        blocked = s.dispatch(
            "execute_robot_action",
            after_operation=1,
            action="gripper",
            gripper_command="release",
            assessment={"holding_state": "holding", "reason": "test"},
        )
        assert blocked.get("reason") == "release_interlock", blocked
        for frame in ("tcp", "base"):
            o = s.dispatch(
                "execute_robot_action",
                after_operation=len(s.ops),
                action="move_relative",
                frame=frame,
                translation_m=[0.001, 0, 0],
                rotation_vector_rad=[0, 0, 0.01 if frame == "tcp" else 0.01],
                assessment=dict(holding_state="holding", reason="test"),
            )
            print(frame, o.get("reason"), o.get("error"))
            assert o["status"] == "completed"
        s.get_robot_snapshot()
        op = s.dispatch(
            "place_on_support",
            x_m=0.30,
            y_m=-0.09,
            after_operation=len(s.ops),
            snapshot_id=s.snap,
        )
        print(op["status"], op.get("reason"), op["stages"])
        assert op["status"] == "completed"
    finally:
        s.close()
    v = evaluate(s.run)
    print(v)
    assert v["placed"]
    assert (
        declarations("C") == declarations("D") == declarations("E") == declarations("F")
    )
    assert not any("grasp" in d["function"]["name"] for d in declarations("A"))


if __name__ == "__main__":
    test()
