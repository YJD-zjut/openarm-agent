"""Development-only paired continuation. Remove superseded images only."""
from research import *


class Compact(Trial):
    def begin(self, sim, hist, ev):
        hist = super().begin(sim, hist, ev)
        frames = [
            m for m in hist if m["role"] == "user" and isinstance(m["content"], list)
        ]
        for m in frames[:-1]:
            m["content"] = "[历史图像已过期；对应快照记录保留]"
        ev["superseded_images"] = 2 * len(frames[:-1])
        return hist


if __name__ == "__main__":
    run("compactV", experiment=Compact("V4", "resumeV", 31, 8))
