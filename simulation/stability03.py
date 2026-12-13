"""Counterfactual continuation with no control changes and no agent interaction."""
from restore import *
from evaluate import evaluate

source = "abcb4bbddc604278af52170378679a4d"
if __name__ == "__main__":
    s = Sim(read(HERE / "runs" / source / "config.json"))
    try:
        restore(s, source, 12)
        print(s.run.name, len(s.trace), s.d.time)
        s.get_robot_snapshot()
        print(s.inspect_scene())
        u = s.d.ctrl.copy()
        s.step(1200)
        assert np.array_equal(s.d.ctrl, u)
    finally:
        s.close()
    print(evaluate(s.run))
