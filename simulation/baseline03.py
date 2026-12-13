from restore import *


class Baseline:
    def __init__(self, key):
        self.key = key

    def setup(self):
        r = self.key == "R24"
        return (
            dict(SCENES["S09" if r else "S08"], case=self.key, seed=31, search_seed=3),
            declarations("D" if r else "A"),
            TASK,
            19 if r else 12,
        )

    def begin(self, sim, hist, ev):
        if self.key == "R24":
            hist, ev["observations"] = restore(
                sim, "613b2325b9034d18b3d9c61dc5932db2", 5
            )
        return hist

    def call(self, sim, n, a, ev):
        return perform(sim, n, a, "D" if self.key == "R24" else "A", ev)


if __name__ == "__main__":
    for k in ["R24", "P1"]:
        run(k, experiment=Baseline(k))
