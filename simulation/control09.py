"""Separate deterministic placement ablation. No answers returned to the agent."""
from general09 import Body, Monitor, np, put, HERE, json
from timing04 import follow
from score09 import score, save, read


def ablate():
    root = HERE / "runs" / "control09"
    root.mkdir()
    # Frozen, before the first hold-out alignment. No test labels.
    src = HERE / "runs" / read(HERE / "runs/desktop09/online-1/run.json")["run"]
    state = [
        json.loads(l)
        for l in (src / "prediction.jsonl").read_text().splitlines()
        if json.loads(l)["kind"] == "innovation"
    ][-1]
    put(root / "prior.json", state)
    rng = np.random.default_rng(94088)
    rows = []
    for i, width in enumerate([80, 87, 92, 98]):
        obj = [*rng.uniform([-0.01, -0.13, -0.25], [0.01, -0.11, 0.25]), "grey"]
        for mode in rng.permutation(["clean", "biased", "reuse", "plain"]).tolist():
            s = Body(
                dict(
                    objects=[obj],
                    shapes09=[["box", [width / 1000, 0.047, 0.052]]],
                    zone=[0.30, -0.09],
                    free_yaw08=True,
                    window04=True,
                    seed=9400 + i,
                    search_seed=3,
                    case=f"{mode}-{width}",
                    predict09=mode != "plain",
                    predictor_bias_px=0 if mode == "clean" else 24,
                )
            )
            s.monitor = Monitor()
            if mode == "reuse":
                s.monitor.bias = np.array(state["after"])
            error = None
            try:
                s.get_robot_snapshot()
                if len(s.views["d415"]) != 1:
                    raise ValueError("ambiguous")
                opt = s.preview(s.snap, "d415", 0, [0.3, -0.09])["options"][0]
                r = s.dispatch("execute_grasp_attempt", preview_id=opt["preview_id"])
                if r["status"] == "completed":
                    s.get_robot_snapshot()
                    s.dispatch(
                        "place_on_support",
                        x_m=0.30,
                        y_m=-0.09,
                        snapshot_id=s.snap,
                        after_operation=1,
                    )
            except ValueError as e:
                error = str(e)
            finally:
                follow(s)
                s.close()
            row = score(s.run, "grey")
            row["error"] = error
            put(root / (row["case"] + ".json"), row)
            rows.append(row)
    save(rows)


if __name__ == "__main__":
    ablate()
