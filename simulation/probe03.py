from research import *
from evaluate import read


def checks():
    sim = Sim()
    try:
        T = fk(sim.d)
        for mode, v in [
            ("rotvec", Rot.from_matrix(T[:3, :3]).as_rotvec()),
            ("position", None),
            ("closing", T[:3, 1]),
            ("approach", T[:3, 2]),
        ]:
            r = solutions(sim, T[:3, 3] + [0, 0, 0.004], mode, v, 2)
            print(mode, r["checked"], len(r["candidates"]))
            assert r["candidates"]
        key = r["candidates"][0]["plan_id"]
        o = sim.dispatch("execute_pose", plan_id=key, holding_state="empty")
        print(o["status"], o.get("error"))
        assert o["status"] == "completed"
        assert (
            sim.dispatch(
                "execute_pose", plan_id=key, holding_state="empty", after_operation=1
            )["status"]
            == "stopped"
        )
        for g in ["P1", "P2", "P3", "P4"]:
            assert not any(
                "grasp" in x["function"]["name"] or "place" in x["function"]["name"]
                for x in contract(g)
            )
    finally:
        sim.close()
    for src, cut in [
        ("06bd22840b5c48ab9d4e0318541fb05d", 12),
        ("613b2325b9034d18b3d9c61dc5932db2", 5),
    ]:
        sim = Sim(read(HERE / "runs" / src / "config.json"))
        try:
            restore(sim, src, cut)
            print(src, sim.run.name, len(sim.trace))
            if cut == 12:
                geo, item = geometry(sim)
                print(geo["association"], item)
                assert item
                try:
                    print(sim.prepare_grasp_preview(item=item))
                except ValueError as e:
                    print(e)
        finally:
            sim.close()
    sim = Sim()
    try:
        sim.get_robot_snapshot()
        print(
            sim.prepare_grasp_preview(
                yaw_start=0, alternatives=True, destination=[0.30, -0.09]
            )
        )
    finally:
        sim.close()


if __name__ == "__main__":
    checks()
