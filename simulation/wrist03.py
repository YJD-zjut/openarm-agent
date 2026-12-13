"""Post-hoc D435 capability probe. Never scored as model autonomy."""
from research import *
from evaluate import read, evaluate

src = "06bd22840b5c48ab9d4e0318541fb05d"
if __name__ == "__main__":
    sim = Sim(read(HERE / "runs" / src / "config.json"))
    try:
        restore(sim, src, 12)
        geo, item = geometry(sim)
        print(sim.run.name, geo["association"], flush=True)
        put(sim.run / "geometry.json", geo)
        assert item and sim.inspect_scene()["d415"] is None
        preview = sim.prepare_grasp_preview(item=item)
        print(preview, flush=True)
        op = sim.dispatch(
            "execute_grasp_attempt",
            preview_id=preview["preview_id"],
            after_operation=len(sim.ops),
        )
        print(op["status"], op.get("reason"))
        sim.get_robot_snapshot()
    finally:
        sim.close()
    print(evaluate(sim.run))
