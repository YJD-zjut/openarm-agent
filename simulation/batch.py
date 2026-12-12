"""Known skill smoke trials. Only evaluator reads post-run physics."""
from backend import Sim, put, HERE, uid
from evaluate import evaluate

cases = {
    "default": {},
    "shifted": dict(objects=[[0.018, -0.13, 0, "red"]]),
    "turned": dict(objects=[[0, -0.12, 0.16, "red"]]),
    "multiple": dict(objects=[[0, -0.12, 0, "red"], [0.07, 0.055, 0.1, "blue"]]),
    "absent": dict(objects=[[0, -0.12, 0, "blue"]]),
    "empty": dict(objects=[]),
}


def batch():
    report = {}
    for label, cfg in cases.items():
        s = Sim(cfg)
        try:
            s.get_robot_snapshot()
            p = s.prepare_grasp_preview()
            op = s.dispatch("execute_grasp_attempt", preview_id=p["preview_id"])
            reason = op.get("reason", op["status"])
            s.get_robot_snapshot()
        except ValueError as exc:
            reason = str(exc)
        finally:
            s.close()
        report[label] = dict(reason=reason, **evaluate(s.run))
        print(label, reason, s.run.name, report[label]["red_lift_hold"], flush=True)
    put(HERE / "runs" / ("batch-" + uid() + ".json"), report)


if __name__ == "__main__":
    batch()
