from trial04 import *
from evidence04 import hypothesis
from score04 import metrics
from evaluate import read


def test():
    A = np.eye(4)
    B = pose([0.01, 0, 0], Rot.from_rotvec([0, 0, 0.1]).as_matrix())
    p = np.array([0, 0.3, 0.3])
    q = B[:3, :3] @ p + B[:3, 3]
    assert hypothesis(A, B, p, q)["comparison"] == "rigid_fits_better"
    assert hypothesis(A, B, p, p)["comparison"] == "static_fits_better"
    assert hypothesis(A, B, p, q, False)["comparison"] == "correspondence_uncertain"
    assert hypothesis(A, A, p, p)["comparison"] == "inconclusive"
    assert hypothesis(A, B, p, np.ones(3))["comparison"] == "neither_fits"
    s = Sim()
    try:
        arm = Arm04("B3", "heldout", 31, 10)
        e = dict(observations=[], search=[])
        data = arm.call(s, "get_robot_snapshot", {}, e)
        plan = s.prepare_grasp_preview()
        t = s.d.time
        assert (
            arm.call(s, "get_action_evidence", dict(evidence_id=s.snap), e)["detail"][
                "summary"
            ]
            == data["evidence"]
        )
        assert plan["preview_id"] in s.plans and t == s.d.time
        try:
            arm.call(s, "get_action_evidence", dict(evidence_id="not-here"), e)
            raise AssertionError()
        except ValueError:
            pass
        assert not any(
            x in json.dumps(arm.archive)
            for x in [
                "qpos",
                "payload",
                "contacts",
                "fixture",
                "window04",
                "physical",
                "held_truth",
            ]
        )
        assert Arm04("B2", "heldout", 31, 10).setup()[1] == arm.setup()[1][:-1]
        print("SE3, contracts, read-only and private field tests passed")
    finally:
        s.close()


if __name__ == "__main__":
    test()
