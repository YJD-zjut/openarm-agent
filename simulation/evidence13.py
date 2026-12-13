"""Development only. Full independent tasks, no oracle. Same agent budget."""
from trial11 import PandaTask, run, spec, HERE
from suite12 import TASKS
import json, time, traceback


class Evidence(PandaTask):
    system = (
        PandaTask.system
        + "根据任务自行提出完成条件，逐项对照有效观测和不确定性，最终给出成功、失败或未知及依据。同步仿真，普通快照不推进物理时间。"
    )

    def setup(self):
        cfg, api, text, n = super().setup()
        self.released = False
        self.used = False
        if cfg["mode"] == "choice":
            api[0] = spec(
                "get_robot_snapshot",
                "获取双相机和本体。完成放置撤离后可选 advance=true，在保持张爪和零运动指令下再运行6个仿真步并获取新观测，限一次。",
                dict(advance=dict(type="boolean")),
            )
        return cfg, api, text, n

    def call(self, s, n, a, e):
        if (
            n == "get_robot_snapshot"
            and self.released
            and not self.used
            and (self.cfg["mode"] == "fixed" or a.get("advance"))
        ):
            before = s.state()
            if s.locked or s.carry is not None or before["steps"] + 6 > 230:
                raise ValueError("advance_not_available")
            self.used = True
            s.snap = None
            s.items.clear()
            s.plans.clear()
            s.frame(dict(settle=6))
            if s.data["error"]:
                s.locked = True
                raise ValueError(str(s.data["error"]))
            return dict(s.observe(), before_sample=before, advanced_steps=6)
        if a.get("advance"):
            raise ValueError("advance_not_available")
        result = super().call(s, n, a, e)
        if n == "place_on_support":
            self.released = result.get("status") == "motion_completed"
        return result


if __name__ == "__main__":
    root = HERE / "runs" / "evidence13"
    root.mkdir()
    for mode, key in [
        ("choice", "B8"),
        ("static", "C26"),
        ("fixed", "B8"),
        ("choice", "C26"),
        ("static", "B8"),
        ("fixed", "C26"),
    ]:
        k = key[0]
        task = (
            TASKS[k].split("/")[1].replace("_", " ")
            + ". Release, withdraw and verify the result."
        )
        label = mode + key
        try:
            run(
                label,
                experiment=Evidence(
                    root,
                    label,
                    dict(initial=int(key[1:]), suite12=k, mode=mode, servo="feedback"),
                    task,
                    None,
                ),
            )
        except Exception:
            (root / (label + ".failure")).write_text(traceback.format_exc())
