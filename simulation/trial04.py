"""B0 basic; B1 full; B2 compact; B3 compact with pull. No truth imports in feedback."""
from research import *
from evidence04 import body, detail, expand


def query_tool():
    return spec(
        "get_action_evidence",
        "按snapshot_id或attempt_id只读展开历史观测对或执行摘要，不产生新观测。",
        dict(evidence_id=s),
        ["evidence_id"],
    )


class Arm04(Trial):
    def __init__(self, g, scene, seed, budget):
        super().__init__(g, scene, seed, budget)
        self.archive = {}
        self.previous = None

    def setup(self):
        cfg, api, task, budget = super().setup()
        cfg["window04"] = True
        if self.scene == "lost_depth":
            cfg["occlude_after"] = True
        if self.scene == "stress":
            cfg.update(mass=0.18, pad_mu=0.08)
        if self.scene == "guard":
            cfg.update(mass=0.18, pad_mu=0.01)
        if self.scene in ("stress", "lost_depth", "guard", "multi"):
            cfg["objects"] = profile("E0", "heldout", self.seed)["objects"]
        if self.scene == "multi":
            cfg["objects"].insert(0, [0.07, 0.055, 0.1, "blue"])
        if self.g == "B3":
            api.append(query_tool())
        return cfg, api, task, budget

    def call(self, sim, n, a, ev):
        if self.g not in ["B0", "B1", "B2", "B3"]:
            return super().call(sim, n, a, ev)
        if n == "get_action_evidence" and self.g == "B3":
            return dict(
                historical=True,
                current_snapshot=sim.snap,
                operation=len(sim.ops),
                detail=expand(self.archive, a["evidence_id"]),
            )
        r = perform(sim, n, a, "C", ev)
        if n == "get_robot_snapshot":
            current = ev["observations"][-1]
            current["T"] = r["tcp_pose"]["T_base_tcp"]
            pair = detail(self.previous, current)
            self.archive[sim.snap] = pair
            self.previous = current
            if self.g != "B0":
                r["evidence"] = pair if self.g == "B1" else pair["summary"]
        if "attempt_id" in r:
            o = sim.ops[r["operation_number"] - 1]
            self.archive[o["attempt_id"]] = body(o, True)
            if self.g != "B0":
                r = body(o, self.g == "B1")
        return r
