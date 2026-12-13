"""Post-hoc controlled repeat. Only evidence returned at geometric refusal changes."""
from unified10 import SimBody, Task, Monitor, run, HERE, put, subprocess, jobs


class EvidenceBody(SimBody):
    def preview10(self, object_id, destination=None):
        result = super().preview10(object_id, destination)
        if result.get("error") == "height_or_visibility_out_of_envelope":
            item = self.memo[object_id][1]
            result["evidence"] = dict(
                stage="pre_ik",
                measurement=object_id,
                edge=item["edge"],
                height_m=item["height"],
                allowed_height_m=[0.046, 0.075],
                depends_on_destination=False,
                physical_reachability="unknown",
                scope="current top-down capability only",
            )
        return result


class EvidenceTask(Task):
    sim_class = EvidenceBody


if __name__ == "__main__":
    root = HERE / "runs" / "feedback10"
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
        if key in ("1", "3"):
            run(key, experiment=EvidenceTask(root, key, cfg, text, m))
