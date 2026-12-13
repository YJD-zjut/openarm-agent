"""Local translation refinement only. Base controller retains limits and veto."""
import numpy as np


class Servo:
    def __init__(self, cfg):
        self.mode = cfg.get("servo", "feedback")
        self.model = np.asarray(cfg.get("coeff", []))
        self.off = False
        self.good = 0
        self.recover = cfg.get("recover", False)
        self.log = []
        self.lag = np.zeros(3)
        self.strikes = 0

    def propose(self, d):
        near = np.linalg.norm(d) < 0.035
        gain = 16 if near and self.mode != "old" else 38
        base = np.clip(gain * d, -0.53, 0.53)
        u = base.copy()
        if self.mode == "pd" and near:
            u = np.clip(38 * d - 24 * self.lag, -0.53, 0.53)
        if self.model.size and near and not self.off:
            # One-step translation prediction. Minimize residual plus bounded
            # deviation from feedback over a short deterministic candidate set.
            choices = np.array(
                [
                    base,
                    np.clip(38 * d, -0.53, 0.53),
                    np.clip(38 * d - 24 * self.lag, -0.53, 0.53),
                    0.5 * base,
                ]
            )
            pred = choices @ self.model[:3] + 100 * self.lag @ self.model[3:]
            cost = np.linalg.norm(pred - 0.45 * d, axis=1) + 0.001 * np.linalg.norm(
                choices - base, axis=1
            )
            u = choices[cost.argmin()]
        return base, u

    def record(self, b, u, y):
        row = dict(
            base=b.tolist(), command=u.tolist(), actual=y.tolist(), fallback=self.off
        )
        if self.model.size:
            pred = np.r_[u, 100 * self.lag] @ self.model
            err = float(np.linalg.norm(pred - y))
            row.update(pred=pred.tolist(), error=err)
            self.strikes = self.strikes + 1 if err > 0.002 else 0
            self.good = self.good + 1 if err < 0.001 else 0
            if self.recover and self.good >= 4:
                self.off = False
            if self.strikes >= 2:
                self.off = True
        self.lag = y
        self.log.append(row)
