"""Post-hoc engineering intervention: bound the support-to-top prism for inspection."""
from unified10 import SimBody, Task, Monitor, run, HERE, put, subprocess, np, axes, jobs


class VolumeBody(SimBody):
    def projection(self, item, tcp):
        lower = dict(item, top=np.array(item["top"]) - axes[:, 2] * item["height"])
        return np.vstack(
            [super().projection(item, tcp), super().projection(lower, tcp)]
        )


class VolumeTask(Task):
    sim_class = VolumeBody


if __name__ == "__main__":
    root = HERE / "runs" / "volume10"
    root.mkdir()
    put(
        root / "version.json",
        dict(
            commit=subprocess.check_output(
                ["git", "rev-parse", "HEAD"], text=True
            ).strip()
        ),
    )
    m = Monitor()
    for key, cfg, text in jobs():
        if key in ("0", "2"):
            run(key, experiment=VolumeTask(root, key, cfg, text, m))
