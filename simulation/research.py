"""V0.3 study profiles. Evaluator is outside the interaction loop."""
from restore import restore
from study import *
from cartesian import solutions

BODY = " Base绝对位姿以TCP原点为准。局部+Z为接近轴，Y为双指运动轴。碰撞网格最远指尖在TCP局部Z约+0.0335m，横向X外宽约0.061m，张开内隙约0.088m，最小指令对应内隙约0.024m。夹持中心随接触深度变化，未标定固定偏置。T_base_optical 把相机光学坐标转换到Base。"
vec = dict(type="array", items=dict(type="number"), minItems=3, maxItems=3)


def contract(g):
    api = declarations("A" if g in ("P1", "K1", "P2", "P3", "P4") else "C")
    if g in ("V1", "V3"):
        api = [
            x
            for x in api
            if x["function"]["name"] not in ["execute_robot_action", "check_motion"]
        ]
    if g in ("P2", "P3", "P4", "P5", "RM", "RL"):
        fields = dict(
            position=vec,
            mode=dict(
                type="string",
                enum=["rotvec"]
                if g == "P2"
                else ["rotvec", "position", "approach", "closing"],
            ),
            vector=vec,
        )
        if g not in ("P2", "P3"):
            fields["count"] = dict(type="integer", minimum=1, maximum=4)
        if g == "RL":
            fields["next_position"] = vec
        api.extend(
            [
                spec(
                    "query_pose",
                    "只读，Base系TCP绝对位置[m]。rotvec的vector为从单位姿态起的绝对旋转向量[rad]。"
                    + (
                        "position模式姿态自由且省略vector，approach或closing的vector为TCP +Z或+Y在Base的单位方向。"
                        if g != "P2"
                        else ""
                    )
                    + ("count为最多返回方案数。" if "count" in fields else "")
                    + ("next_position可检查同姿态后继位置。" if g == "RL" else ""),
                    fields,
                    ["position", "mode"],
                ),
                spec(
                    "execute_pose",
                    "执行当前查询方案，运动或新快照使方案过期。",
                    dict(
                        plan_id=s,
                        holding_state=dict(
                            type="string",
                            enum=["empty", "candidate", "holding", "unknown"],
                        ),
                        after_operation=number,
                    ),
                    ["plan_id", "holding_state"],
                ),
            ]
        )
    if g in ("F1", "F2", "V3", "V4"):
        f = next(
            x["function"]
            for x in api
            if x["function"]["name"] == "prepare_grasp_preview"
        )
        if g.startswith("F"):
            f["description"] += "返回多个局部方案，自主选取preview_id。"
            if g == "F2":
                f["parameters"]["properties"]["destination"] = dict(
                    type="array", items=dict(type="number"), minItems=2, maxItems=2
                )
                f[
                    "description"
                ] += "可选destination为后继放置区域Base XY米，返回估计负载名义运输下放撤离路径筛查，不保证带载可行。"
        else:
            f["description"] += "可用当前任一相机或一致双视角。"
    if g == "E3":
        api.append(spec("evidence_history", "只读最近四次快照证据，历史状态可能过期。"))
    return api


def geometry(sim):
    obs = evidence(sim, None)
    good = {}
    for k, v in obs["views"].items():
        item = v["estimate"]
        v["source"] = k
        v["T_base_optical"] = sim.frames[k][2].round(6).tolist()
        v["visibility"] = (
            "not_seen"
            if not v["red_pixels"]
            else "insufficient_depth_or_area"
            if not item
            else "partial_or_uncertain"
        )
        if item and max(abs(np.array(item["span"]) - 0.05)) <= 0.009:
            good[k] = item
            v["visibility"] = "compatible_surface"
    obs["association"] = "unknown"
    item = None
    if len(good) == 2:
        a, b = good.values()
        gap = np.linalg.norm(np.subtract(a["top"], b["top"]))
        yaw = abs((a["yaw"] - b["yaw"] + np.pi / 4) % (np.pi / 2) - np.pi / 4)
        obs.update(gap_m=float(gap), yaw_gap_rad=yaw, association="conflict")
        if gap < 0.007 and yaw < 0.14:
            obs["association"] = "consistent_red_surface"
            item = dict(a, top=np.mean([a["top"], b["top"]], axis=0).tolist())
    elif good:
        obs["association"] = "single_" + next(iter(good))
        item = next(iter(good.values()))
    return obs, item


def profile(g, scene, seed):
    cfg = dict(SCENES.get(scene, {}), seed=seed, search_seed=3)
    if scene in ("heldout", "transfer", "difficult"):
        rng = np.random.default_rng(seed)
        cfg["objects"] = [
            [*rng.uniform([-0.014, -0.13, -0.22], [0.012, -0.11, 0.22]), "red"]
        ]
        if scene == "transfer":
            cfg["zone"] = [0.30, -0.09]
        if scene == "difficult":
            cfg["mass"] = 0.18
    if scene == "heavy":
        cfg["mass"] = 0.24
    if scene == "blind":
        cfg["occlude_after"] = True
    return cfg


class Trial:
    def __init__(self, g, scene, seed, budget):
        self.g = g
        self.scene = scene
        self.seed = seed
        self.budget = budget

    def setup(self):
        g = self.g
        if self.scene == "resumeP":
            cfg = profile(g, "S08", self.seed)
        elif self.scene == "resumeV":
            cfg = profile(g, "S05", self.seed)
        else:
            cfg = profile(g, self.scene, self.seed)
        cfg.update(case=g + "-" + self.scene + "-" + str(self.seed), budget=self.budget)
        return (
            cfg,
            contract(g),
            TASK
            if "zone" not in cfg
            else "请用右臂将桌面红色方块抓起并抬离桌面，放到Base平面坐标(0.30,-0.09)米为中心、半径0.015米的桌面区域，释放并撤离，确认实际结果。",
            self.budget,
        )

    def begin(self, sim, hist, ev):
        if self.scene in ("resumeP", "resumeV"):
            source = (
                "abcb4bbddc604278af52170378679a4d"
                if self.scene == "resumeP"
                else "06bd22840b5c48ab9d4e0318541fb05d"
            )
            hist, ev["observations"] = restore(sim, source, 12)
        elif self.g.startswith("R"):
            hist, ev["observations"] = restore(
                sim, "613b2325b9034d18b3d9c61dc5932db2", 5
            )
            if self.g == "RS":
                old = json.loads(hist[-1]["content"])
                old["diagnostic"] = dict(
                    failed_phase="transport IK",
                    scope="one configuration",
                    executed=False,
                    terminal_pose_changed=False,
                )
                hist[-1]["content"] = json.dumps(old)
        elif self.g != "P1":
            hist[0]["content"] += (
                BODY + " 右臂7轴限位[rad]=" + str(sim.m.jnt_range[9:16].round(3).tolist())
            )
        return hist

    def call(self, sim, n, a, ev):
        g = self.g
        if n == "query_pose":
            return solutions(sim, **a)
        if n == "evidence_history":
            return dict(history=ev["observations"][-4:], current_id=sim.snap)
        if n == "prepare_grasp_preview" and g in ("F1", "F2", "V3", "V4"):
            start = clock()
            initial = len(sim.candidates)
            try:
                if g.startswith("V"):
                    if not sim.snap:
                        raise ValueError("snapshot required")
                    source, item = geometry(sim)
                    if not item:
                        return dict(
                            error="insufficient_or_conflicting_views",
                            association=source["association"],
                        )
                    return dict(
                        sim.prepare_grasp_preview(**a, item=item),
                        association=source["association"],
                    )
                return sim.prepare_grasp_preview(**a, alternatives=True)
            finally:
                ev["search"].append(
                    dict(
                        elapsed_s=clock() - start,
                        checked=len(sim.candidates) - initial,
                        snapshot=sim.snap,
                    )
                )
        mode = "C" if g.startswith("E") else "A" if g.startswith(("P", "K")) else "D"
        result = perform(sim, n, a, mode, ev)
        if g in ("E1", "E2", "E3") and "attempt_id" in result:
            op = sim.ops[result["operation_number"] - 1]
            result.update(
                actual_base=op["actual_base"],
                body=op["body"],
                observation_before=op["observation_before"],
            )
        if n == "get_robot_snapshot" and g in ("E2", "E3", "V1", "V2", "V3", "V4"):
            obs = ev["observations"][-1]
            geom, _ = geometry(sim)
            obs["association"] = geom["association"]
            for k, v in obs["views"].items():
                v.update(geom["views"][k])
                if "apparent_top_delta_m" in v:
                    diff = np.linalg.norm(
                        np.subtract(v["apparent_top_delta_m"], obs["tcp_change_m"])
                    )
                    motion = np.linalg.norm(obs["tcp_change_m"])
                    v.update(
                        mismatch_m=float(diff),
                        comparison="small_motion"
                        if motion < 0.008
                        else "consistent_with_comotion"
                        if diff < 0.005
                        else "divergent_or_occluded",
                    )
            result["observed_evidence"] = obs
        return result


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        g, scene, seed, budget = arg.split(":")
        run(arg, experiment=Trial(g, scene, int(seed), int(budget)))
