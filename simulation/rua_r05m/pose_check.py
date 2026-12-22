"""Development initial-state checks, not a grasp witness or model evaluation."""
import json
import os
from pathlib import Path

from rua_r05m.new_task import NewTask


def main():
    rows = []
    for key in ("R05N01", "R05N02"):
        task = NewTask(key)
        cfg, _, _, _ = task.setup()
        sim = task.sim_class(cfg)
        try:
            state = sim.get_robot_state()
            snapshot = sim.get_robot_snapshot()
            assert not sim.locked and not sim.ops
            rows.append(dict(
                key=key, run=sim.run.name, config=cfg, state=state,
                snapshot_id=snapshot["snapshot_id"], initialization_only=True,
                meaning="Native initial bounds/collision checks and settling passed; no grasp feasibility conclusion."
            ))
        finally:
            sim.close()
    assert rows[0]["state"]["joint_state"]["position"] != rows[1]["state"]["joint_state"]["position"]
    Path(os.environ["R04_OUTPUT"], "initial.json").write_text(json.dumps(rows, indent=2))
    print("two native initial states, fresh dual observations, zero action requests; no model calls")


if __name__ == "__main__":
    main()
