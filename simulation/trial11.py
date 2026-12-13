"""Shared model runtime. Evaluation runs only after control exits."""
from unified10 import Task, run, HERE, spec, put, Monitor, jobs, subprocess
from bridge11 import Arm, CAMS
import sys


class PandaTask(Task):
    sim_class = Arm
    cameras = CAMS
    system = "仅Panda仿真，双相机顺序agentview、robot0_eye_in_hand。世界坐标米，平行夹爪开度约78mm，opening_m为双指反馈间距，不能单独证明持物。每次观察更新快照及关联定位和预览，每次运动使其失效。图像左边和上边数字为0–1000坐标刻度。after_operation必须等于最新反馈中的operation_number，初始为0。动作回执不代表物体效果。依据视觉和反馈自主操作并报告结果。"

    def setup(self):
        _, api, _, _ = super().setup()
        st = dict(type="string")
        api[0] = spec("get_robot_snapshot", "获取当前双相机与本体，生成新快照")
        api[1] = spec("get_robot_state", "末端与夹爪反馈")
        api[2]["function"]["description"] = "用有效preview_id执行选定夹持与抬升，基于反馈闭环跟踪。"
        api[4] = spec(
            "prepare_grasp_preview",
            "按当前定位id生成局部夹持候选，按姿态变化和距离排序。",
            dict(object_id=st),
            ["object_id"],
        )
        api[5] = spec(
            "place_on_support",
            "按当前支撑目标的定位id搬运、松开及撤离。仅适用空旷低矮支撑面。",
            dict(snapshot_id=st, after_operation=dict(type="integer"), target_id=st),
            ["snapshot_id", "after_operation", "target_id"],
        )
        api[6]["function"]["parameters"]["properties"]["camera"]["enum"] = list(CAMS)
        self.receipts = {}
        return self.cfg, api, self.text, 14

    def call(self, s, n, a, e):
        if n == "get_robot_snapshot":
            return s.observe()
        if n == "get_robot_state":
            return s.state()
        if n == "get_operation_status":
            return self.receipts[a["operation_number"]]
        if n == "locate_object":
            return s.measure(**a)
        if n == "prepare_grasp_preview":
            return s.preview(**a)
        if (
            not s.snap
            or a.get("snapshot_id", s.snap) != s.snap
            or a.get("after_operation", s.ops) != s.ops
        ):
            raise ValueError(
                f"snapshot_or_operation_mismatch: current operation_number={s.ops}"
            )
        if n == "execute_grasp_attempt":
            key = a["preview_id"]
            if key not in s.plans or s.carry is not None:
                raise ValueError("invalid_plan_or_loaded")
            fn = s.grasp
        elif n == "place_on_support":
            key = a["target_id"]
            if key not in s.items or s.carry is None:
                raise ValueError("invalid_target_or_no_load_estimate")
            try:
                s.placement(key)
            except ValueError as exc:
                return dict(
                    status="not_started",
                    reason=str(exc),
                    operation_number=s.ops,
                    refresh_required=False,
                )
            fn = s.place
        else:
            raise ValueError("unsupported")
        before = s.state()
        s.ops += 1
        s.snap = None
        reason = ""
        try:
            fn(key)
        except ValueError as exc:
            reason = str(exc)
            s.locked = True
        finally:
            s.items.clear()
            s.plans.clear()
        rec = dict(
            operation_number=s.ops,
            before=before,
            after=s.state(),
            status="interrupted" if reason else "motion_completed",
            reason=reason,
            refresh_required=True,
        )
        self.receipts[s.ops] = rec
        return rec


if __name__ == "__main__":
    root = HERE / "runs" / sys.argv[1]
    root.mkdir()
    put(
        root / "version.json",
        dict(
            commit=subprocess.check_output(
                ["git", "rev-parse", "HEAD"], text=True
            ).strip()
        ),
    )
    for key in sys.argv[2:]:
        if key.startswith("c"):
            from curved11 import CurvedTask

            _, cfg, text = list(jobs())[int(key[1:])]
            cfg["settle11"] = 4000
            cfg["objects"] = cfg["objects"][:1]
            cfg["shapes09"] = cfg["shapes09"][:1]
            run(key, experiment=CurvedTask(root, key, cfg, text, Monitor()))
            continue
        if key.startswith("p"):
            task = PandaTask(
                root,
                key,
                dict(initial=int(key[1:])),
                "Pick up the black bowl from table center and place it on the plate. Release, withdraw and verify the result.",
                None,
            )
        else:
            from local11 import LocalTask

            _, cfg, text = list(jobs())[int(key)]
            task = LocalTask(root, key, cfg, text, Monitor())
        run(key, experiment=task)
