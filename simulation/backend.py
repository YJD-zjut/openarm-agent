"""In-process simulation only. No network or device dispatch."""
from plan import PADS, contact_name
import ast, sys, time, uuid
from PIL import Image
from jsonschema import validate
from model import *
from plan import Planner, fk, collisions, Rot
from vision import capture, detect

sys.path[:0] = [str(ROOT / "src"), str(ROOT / "integrations/codex_openarm_mcp/src")]
from openarm_mcp.action_effect import delta, residual

# Load only pure schema declarations, never the worker or its process imports.
src = ROOT / "integrations/codex_openarm_mcp/src/openarm_mcp/robot_actions.py"
declarations = [
    n
    for n in ast.parse(src.read_text()).body
    if isinstance(n, ast.FunctionDef) and n.name in ("schema", "model_schema")
]
scope = {}
exec(compile(ast.Module(body=declarations, type_ignores=[]), str(src), "exec"), scope)
SCHEMA = scope["schema"]()


def put(path, v):
    path.write_text(json.dumps(v, ensure_ascii=False, allow_nan=False, indent=1))


def uid():
    return uuid.uuid4().hex


def target(start, a):
    r = start[:3, :3]
    u = np.asarray(a["translation_m"])
    w = Rot.from_rotvec(a["rotation_vector_rad"]).as_matrix()
    tcp = a["frame"] == "tcp"
    return pose(start[:3, 3] + (r @ u if tcp else u), r @ w if tcp else w @ r)


class TransportSearchFailure(ValueError):
    """Carry only planner-stage counts from this call, never contact truth."""
    def __init__(self, log):
        super().__init__("bounded_transport_search_failed")
        from collections import Counter
        self.summary = dict(
            attempted_yaws=len(log),
            first_failed_check_counts=dict(Counter(row["result"] for row in log)),
            global_feasibility=None,
            scope="Bounded local search. transport_ik and support_ik denote unsolved "
                  "carry and lower waypoints. Later checks may not have run. "
                  "No action permission or physical outcome inferred.",
        )


        predicted = [dict(yaw_delta_deg=row['yaw_delta_deg'], stage=row['result'],
                          pair_gap_m=row['first_predicted_pair']) for row in log
                     if 'first_predicted_pair' in row]
        if predicted:
            self.summary.update(first_predicted_pairs=predicted,
                                prediction_scope="First rejected pair in each blocked sampled sweep. "
                                "Signed gap in metres, prediction only, not observed contact.")


class Sim:
    def __init__(self, cfg=None, planner=Planner):
        cfg = self.cfg = cfg or {}
        self.run = HERE / "runs" / uid()
        self.run.mkdir(parents=True)
        self.rng = np.random.default_rng(cfg.get("seed", 3))
        put(self.run / "config.json", cfg)
        put(self.run / "camera_model.json", K)
        m = self.m = make(cfg)
        d = self.d = mj.MjData(m)
        d.qpos[:18] = cfg.get("q0", [0, 0, 0, 1.57, 0, 0, 0, 0.044, 0.044] * 2)
        if not np.all(
            (m.jnt_range[:18, 0] <= d.qpos[:18]) & (d.qpos[:18] <= m.jnt_range[:18, 1])
        ):
            raise ValueError("joint bounds")
        d.ctrl[:] = d.qpos[np.r_[0:8, 9:17]]
        mj.mj_forward(m, d)
        if collisions(m, d):
            raise ValueError("initial collision")
        self.planner = planner(m)
        self.search_rng = np.random.default_rng(
            cfg.get("search_seed", cfg.get("seed", 3))
        )
        self.renderer = None
        self.frames = {}
        self.snap = None
        self.plans = {}
        self.ops = []
        self.trace = []
        self.stages = []
        self.candidates = []
        self.layout = {
            f"block{i}": int(m.jnt_qposadr[m.body(f"object{i}").jntadr[0]])
            for i in range(len(cfg.get("objects", [0])))
        }
        put(self.run / "layout.json", self.layout)
        self.locked = False
        if cfg.get("margin11"):
            self.planner.clearance = (m.geom("barrier").id,
                [j for j in range(m.ngeom) if contact_name(m,j).startswith("block") or contact_name(m,j) in PADS], cfg["margin11"])
        self.latest = None
        self.lost = 0
        self.step(450)

    def _integrate(self):
        mj.mj_step(self.m, self.d)

    def forbidden_collision(self):
        # Default is the original unconditional check. An isolated simulation
        # can specialize the treatment of a registered pair on a solved step.
        return collisions(self.m, self.d, self.planner.allowed)

    def unexpected_table_contact(self, names):
        # Default table rule is unchanged. An opt-in simulated departure can
        # bind this pair to the closing stage. All other guards stay below.
        return "front_table" in names and not self.planner.support

    def step(self, n):
        for _ in range(n):
            self._integrate()
            if self.d.time < 0 or not np.isfinite(self.d.qpos).all():
                raise ValueError("instability")
            if self.forbidden_collision():
                self.locked = True
                put(self.run / "collision.json", [self.d.time, self.contacts()])

                raise ValueError("collision_stop")
            if self.planner.payload:
                addr, rel = self.planner.payload
                names = self.touch()
                self.lost = 0 if PADS <= names else self.lost + 1
                slip = np.linalg.norm(
                    (fk(self.d) @ rel)[:3, 3] - self.d.qpos[addr : addr + 3]
                )
                if (
                    self.lost > 8
                    or slip > 0.005
                    or self.unexpected_table_contact(names)
                    or any(
                        c.dist < -0.0015
                        and {contact_name(self.m,i) for i in c.geom}
                        == {self.planner.allowed, "front_table"}
                        for c in self.d.contact
                    )
                ):
                    self.locked = True
                    raise ValueError("load_guard_stop")
            if round(self.d.time * 1000) % 10 == 0:
                self.trace.append(
                    (
                        self.d.time,
                        self.d.qpos.copy(),
                        self.d.qvel.copy(),
                        self.d.ctrl.copy(),
                        self.contacts(),
                    )
                )
        mj.mj_forward(self.m, self.d)

    def touch(self):
        return {
            x for pair in self.contacts() if self.planner.allowed in pair for x in pair
        }

    def association_center(self, item):
        return np.array(item["top"]) - axes[:,2]*.025

    def arm_contact(self):
        if self.planner.allowed:
            raise ValueError("already_armed")
        if self.latest is None:
            return
        # private safety association; only the observed red target can be pinched
        for i, (_, _, _, color) in enumerate(
            self.cfg.get("objects", [[0, 0, 0, "red"]])
        ):
            if (
                color == "red"
                and np.linalg.norm(self.d.body(f"object{i}").xpos - self.latest) < 0.017
            ):
                self.planner.allowed = f"block{i}"
                return

    def latch_guard(self):
        if PADS <= self.touch():
            addr = self.layout[self.planner.allowed]
            b = self.d.body("object" + self.planner.allowed[5:])
            self.planner.payload = (
                addr,
                np.linalg.inv(fk(self.d)) @ pose(b.xpos, b.xmat.reshape(3, 3)),
            )
            self.planner.support = "front_table" in self.touch()
        elif self.touch() & PADS or self.d.qpos[16] > 0.016:
            self.locked = True
            raise ValueError("uncertain_closure_stop")
        else:
            self.planner.allowed = None

    def release(self):
        if self.planner.payload and (
            "front_table" not in self.touch() or not PADS <= self.touch()
        ):
            raise ValueError("release_interlock")
        self.planner.payload = None
        self.move(self.d.ctrl[8:15].copy(), 0.044, "release")
        self.planner.allowed = None
        self.planner.support = False

    def place(self, x_m, y_m):
        if not self.snap or not self.planner.payload or not PADS <= self.touch():
            raise ValueError("placement_precondition")
        surface = table + axes[:, 2] * half[2]
        xy = np.array([x_m, y_m])
        z = surface[2] - np.dot(axes[:2, 2], xy - surface[:2]) / axes[2, 2]
        T = fk(self.d)
        if np.dot(T[:3, 2], axes[:, 2]) > -0.999:
            raise ValueError("unsupported_orientation")
        if self.cfg.get("free_yaw08"):
            from transport08 import routes
            log = []
            route = routes(self.m, self.d, T[:3,:3], xy, z, self.d.qpos[9:16], self.planner, log, getattr(self,"grasp_height",.05), self.cfg.get("hybrid11"),
                lower_tcp_above_table=getattr(self,"lower_tcp_above_table",None))
            put(self.run / f"transport-{len(self.ops)}.json", log)
            if route is None:
                raise TransportSearchFailure(log)
            u, q = route
        else:
            T[:2, 3] = xy
            T[2, 3] = z + 0.121
            u = self.planner.ik(T, self.d.qpos[9:16])
            if u is None:
                raise ValueError("transport_ik")
            T[2, 3] = z + 0.03945
            q = self.planner.ik(T, u)
            if q is None:
                raise ValueError("support_ik")
        if self.cfg.get("free_yaw08") and self.cfg.get("hybrid11"):
            for via in log[-1]["carry"]["path"][1:-1]:
                self.move(np.array(via), 0.012, "carry_detour")
        self.move(u, 0.012, "carry")
        self.planner.support = True
        self.move(q, 0.012, "lower")
        self.release()
        self.move(u, 0.044, "withdraw")
        self.step(1100)

    def contacts(self):
        return [
            (contact_name(self.m,c.geom1), contact_name(self.m,c.geom2))
            for c in self.d.contact
        ]

    def close(self):
        if self.renderer:
            self.renderer.close()
        put(self.run / "operations.json", self.ops)
        put(self.run / "candidates.json", self.candidates)
        put(self.run / "stages.json", self.stages)
        t, q, v, u, c = zip(*self.trace)
        np.savez_compressed(self.run / "physics.npz", time=t, qpos=q, qvel=v, ctrl=u)
        put(self.run / "contacts.json", c)

    def get_robot_state(self):
        return dict(
            simulation=True,
            run_id=self.run.name,
            sim_time=self.d.time,
            operation_number=len(self.ops),
            joint_state=dict(
                name=[self.m.joint(i).name for i in range(18)],
                position=self.d.qpos[:18].tolist(),
            ),
            tcp_pose=dict(T_base_tcp=fk(self.d).tolist(), source="sim_encoder_FK"),
            slide_m=float(self.d.qpos[16]),
        )

    def get_robot_snapshot(self):
        if self.renderer is None:
            self.renderer = mj.Renderer(self.m, height=480, width=640)
        self.snap = uid()
        self.plans.clear()
        out = dict(snapshot_id=self.snap, frames={}, **self.get_robot_state())
        for n in K:
            rgb, z, T = capture(self.m, self.d, self.renderer, n)
            if self.cfg.get("depth_noise"):
                z = np.where(
                    z > 0,
                    np.maximum(
                        0, z + self.rng.normal(0, self.cfg["depth_noise"], z.shape)
                    ),
                    0,
                ).astype("f")
            if n == "d415":
                if "mask" in self.cfg:
                    l, h = self.cfg["mask"]
                    rgb[:, l:h] = 0
                    z[:, l:h] = 0
                if "drop" in self.cfg:
                    z[self.rng.random(z.shape) < self.cfg["drop"]] = 0
            if (
                self.cfg.get("occlude_after")
                and self.ops
                and self.ops[-1]["status"] != "started"
            ):
                z[:] = 0
            self.frames[n] = rgb, z, T
            stem = self.snap + n
            Image.fromarray(rgb).save(self.run / (stem + ".png"))
            np.save(self.run / (stem + ".npy"), z)
            out["frames"][n] = dict(
                camera_name=n,
                revision=stem,
                sim_time=self.d.time,
                T_base_optical=T.tolist(),
                components=dict(
                    image=stem + ".png",
                    depth_m=stem + ".npy",
                    intrinsics=K[n],
                    aligned=True,
                    invalid_depth=0,
                ),
            )
        est = self.inspect_scene()
        item = est["d415"] or est["d435"]
        self.latest = self.association_center(item) if item else None
        put(self.run / (self.snap + ".json"), out)
        return out

    def camera(self, name, snapshot_id):
        if snapshot_id != self.snap or not self.snap:
            raise ValueError("stale_snapshot")
        rgb, z, T = self.frames[name]
        return dict(
            snapshot_id=self.snap,
            camera_name=name,
            sim_time=self.d.time,
            intrinsics=K[name],
            T_base_optical=T.tolist(),
            image=rgb.copy(),
            depth_m=z.copy(),
        )

    def inspect_scene(self):
        if not self.snap:
            raise ValueError("snapshot required")
        return {n: detect(self.frames[n], n) for n in K}

    def move(self, q, f, label):
        m, d = self.m, self.d
        a = d.ctrl[8:].copy()
        b = np.r_[q, f]
        if np.any(b < m.actuator_ctrlrange[8:, 0]) or np.any(
            b > m.actuator_ctrlrange[8:, 1]
        ):
            raise ValueError("limit")
        bad = self.planner.check(d, [d.qpos[9:16], q])
        if bad:
            raise ValueError("planned collision")
        n = int(max(0.65, 1.9 * np.max(abs(a[:7] - b[:7]))) * 1000)
        # Optional isolated simulation retiming. Preserve the original sweep,
        # controller, dwell, checks and default timing. A changed command path
        # must ALSO pass the complete nominal sweep below.
        axis_commands = None
        retime = getattr(self, "segment_progress", None)
        profile = retime(label, n) if retime else None
        if profile is not None:
            progress, metadata = profile
            if np.ndim(progress) == 2 and getattr(self, "axis_withdrawal", False):
                from rua_r08f.axis_timing import swept_commands
                axis_commands, metadata = swept_commands(self, label, n, a, b, progress, metadata)
            elif (len(progress) < n or np.ndim(progress) != 1 or not np.isfinite(progress).all()
                    or progress[0] <= 0 or progress[-1] != 1 or not np.all(np.diff(progress) > 0)):
                raise ValueError("invalid_segment_progress")
            n = len(progress)
        alignment = label == "alignment" and getattr(self, "alignment_profile", None)
        if alignment:
            if profile is not None:
                raise ValueError("conflicting_alignment_profile")
            from rua_r08f.alignment_path import swept_alignment
            axis_commands, metadata = swept_alignment(self, a, b, n, alignment)
            if axis_commands is not None:
                n = len(axis_commands)
        stage = dict(
            label=label,
            initial_time=d.time,
            initial_tcp=fk(d).tolist(),
            q_goal=q.tolist(),
            slide_goal=f,
            duration_ms=n,
        )
        if profile is not None or alignment:
            stage["retiming"] = metadata
        self.goal_R(q)
        stage["nominal_tcp"] = fk(self.planner.test).tolist()
        stage["peak_joint_tracking_rad"] = 0.0
        self.stages.append(stage)
        self.step(self.cfg.get("latency_steps", 0))
        # Isolated, opt-in empty approach only. An interruption can supply
        # a checked stopping trajectory, never a new destination or writer.
        brake = getattr(self, "approach_brake", None) if label == "approach" else None
        tracking_goal = q
        for i in range(1, n + 1):
            t = i / n
            if axis_commands is not None:
                d.ctrl[8:] = axis_commands[i-1]
            elif profile is None:
                d.ctrl[8:] = a + (b - a) * t * t * (3 - 2 * t)
            else:
                d.ctrl[8:] = a + (b - a) * progress[i-1]
            self.step(1)
            stage["peak_joint_tracking_rad"] = max(
                stage["peak_joint_tracking_rad"],
                float(np.max(abs(d.ctrl[8:15] - d.qpos[9:16]))),
            )
            if brake and self.steering.has_pending():
                tail = brake(stage, a, b, i)
                brake = None
                if tail is not None:
                    for command in tail:
                        d.ctrl[8:] = command
                        self.step(1)
                        stage["peak_joint_tracking_rad"] = max(
                            stage["peak_joint_tracking_rad"],
                            float(np.max(abs(d.ctrl[8:15] - d.qpos[9:16]))),
                        )
                    tracking_goal = tail[-1, :7]
                    break
        self.step(450)
        stage.update(
            actual_tcp=fk(d).tolist(), finished_time=d.time, slide_m=float(d.qpos[16])
        )
        stage["residual"] = delta(np.array(stage["nominal_tcp"]), fk(d), "base")
        if self.planner.payload and "front_table" not in self.touch():
            self.planner.support = False
        if np.max(abs(d.qpos[9:16] - tracking_goal)) > 0.012:
            raise ValueError("tracking_error")

    def solve(self, a):
        validate(a, SCHEMA)
        return self._relative_kinematics(a)

    def _relative_kinematics(self, a):
        # FK, IK and the original swept collision test. No dispatch or approval.
        if a["action"] != "move_relative":
            raise ValueError("relative only")
        T = target(fk(self.d), a)
        q = self.planner.ik(T, self.d.qpos[9:16])
        if q is None:
            raise ValueError("ik_unreachable")
        if self.planner.check(self.d, [self.d.qpos[9:16], q]):
            raise ValueError("planned collision")
        return T, q

    def check_motion(self, **a):
        T, q = self.solve(a)
        return dict(feasible=True, goal_tcp=T.tolist(), executed=False)

    def prepare_grasp_preview(
        self, budget=64, yaw_start=90, item=None, alternatives=False, destination=None
    ):
        return self._preview_search(budget, yaw_start, item, alternatives, destination)

    def _preview_search(self, budget, yaw_start, item, alternatives, destination, *, proposals=None,
                        angles=None, blocked=None):
        offset = len(self.candidates)
        self.plans.clear()
        found = []
        item = item if item is not None else self.inspect_scene()["d415"]
        if not item:
            raise ValueError("insufficient RGB-D evidence")
        if not hasattr(self, "orientations") and np.max(abs(np.array(item["span"]) - 0.05)) > 0.009:
            raise ValueError("incompatible surface")
        q0 = self.d.qpos[9:16]
        center = np.array(item["top"]) - axes[:, 2] * getattr(self,"insertion",.010)
        if self.d.qpos[16] < 0.038:
            raise ValueError("not open")
        if angles is None:
            angles = self.orientations(item) if hasattr(self,"orientations") else [yaw_start - i*90 for i in range(4)]
        for yaw in angles:
            R = (
                axes
                @ Rot.from_euler(
                    "ZX", [item["yaw"] + np.deg2rad(yaw), np.pi]
                ).as_matrix()
            )
            rise = self.clearance(item, center, R) if hasattr(self,"clearance") else .081
            # Both seed sources pass the same IK, approach and sweep checks.
            regular = proposals is None
            seeds = range(16) if regular else proposals(pose(center, R), q0.copy())
            for i in seeds:
                if regular and len(self.candidates) - offset >= budget:
                    if found:
                        return dict(options=found, executed=False)
                    raise ValueError("candidate_search_exhausted")
                if regular:
                    seed = q0 if not i else self.search_rng.uniform(*self.m.jnt_range[9:16].T)
                else:
                    seed = np.asarray(i["q"], dtype=float)
                    if (seed.shape != q0.shape or not np.isfinite(seed).all() or
                            (seed < self.m.jnt_range[9:16,0]).any() or (seed > self.m.jnt_range[9:16,1]).any()):
                        raise RuntimeError("invalid supplemental IK proposal")
                q = self.planner.ik(pose(center, R), seed)
                u = (
                    self.planner.ik(pose(center + axes[:, 2] * .081, R), q)
                    if q is not None
                    else None
                )
                view = u if rise==.081 or u is None else self.planner.ik(pose(center + axes[:,2]*rise,R),u)
                why = "ik" if view is None else self.planner.check(self.d, [q0, u, view, q, u])
                self.candidates.append(
                    dict(
                        snapshot_id=self.snap,
                        yaw_deg=yaw,
                        seed=seed.tolist(),
                        **({} if regular else dict(source="kdl", proposal=i["seed"], ik_status=i["status"], residual=i["error"])),
                        rejected=why,
                        stage=("contact_ik" if q is None else "approach_ik" if u is None else "inspection_ik" if view is None else "collision" if why else "clear"),
                    )
                )
                if why and view is not None and blocked is not None:
                    # Retain the already solved poses for an optional, read-only
                    # route search. The direct rejection stays in the record.
                    blocked.append((len(self.candidates)-1, u, view, q, center))
                if not why:
                    key = uid()
                    self.plans[key] = (self.snap, u, q, center)
                    if rise!=.081:
                        self.view_plans[key]=view
                    if alternatives:
                        row = dict(
                            preview_id=key,
                            yaw_deg=yaw,
                            joint_travel_rad=float(np.linalg.norm(u - q0)),
                        )
                        if destination is not None:
                            row["nominal_transport"] = self.lookahead(
                                u, destination, item
                            )
                        found.append(row)
                        break
                    return dict(
                        preview_id=key,
                        estimate=item,
                        feasible=True,
                        attempts=len(self.candidates) - offset,
                        executed=False,
                    )
        if found:
            return dict(options=found, executed=False)
        raise ValueError("candidate_search_exhausted")

    def lookahead(self, u, xy, item):
        # Sweep a sensed box on independent planning data. No live qpos edits.
        R = self.goal_R(u)
        t = table + axes[:, 2] * half[2]
        z = t[2] - np.dot(axes[:2, 2], np.array(xy) - t[:2]) / axes[2, 2]
        if self.cfg.get("free_yaw08"):
            from transport08 import routes
            approx = self.association_center(item)
            matches = [(b,adr) for b,adr in self.layout.items()
                       if np.linalg.norm(self.d.qpos[adr:adr+3]-approx)<0.017]
            if len(matches)!=1:
                return "association_uncertain"
            proxy = Planner(self.m)
            proxy.allowed,addr = matches[0]
            proxy.clearance = self.planner.clearance
            proxy.payload = (addr,pose([0,0,item["height"]/2-getattr(self,"insertion",.010)],R.T @ axes @ Rot.from_euler("z",item["yaw"]).as_matrix()))
            log = []
            route = routes(self.m,self.d,R,xy,z,u,proxy,log,getattr(self,"grasp_height",.05),self.cfg.get("hybrid11"))
            if route is None:
                return "bounded_transport_search_failed"
            return "nominal_path_clear"
        p = self.planner.ik(pose([*xy, z + 0.121], R), u)
        if p is None:
            return "transport_ik_failed"
        q = self.planner.ik(pose([*xy, z + 0.03945], R), p)
        if q is None:
            return "lower_ik_failed"
        approx = np.array(item["top"]) - axes[:, 2] * 0.025
        nearby = [
            b
            for b, adr in self.layout.items()
            if np.linalg.norm(self.d.qpos[adr : adr + 3] - approx) < 0.017
        ]
        if len(nearby) != 1:
            return "association_uncertain"
        proxy = Planner(self.m)
        proxy.allowed = nearby[0]
        addr = self.layout[proxy.allowed]
        box_R = axes @ Rot.from_euler("z", item["yaw"]).as_matrix()
        proxy.payload = (addr, pose([0, 0, 0.015], R.T @ box_R))
        if proxy.check(self.d, [u, p]):
            return "nominal_carry_blocked"
        proxy.support = True
        if proxy.check(self.d, [p, q]):
            return "nominal_lower_blocked"
        after = mj.MjData(self.m)
        after.qpos[:] = proxy.test.qpos
        proxy.payload = None
        proxy.allowed = None
        if proxy.check(after, [q, p]):
            return "nominal_retreat_blocked"
        return "nominal_path_clear"

    def dispatch(self, tool, **args):
        if self.locked:
            raise ValueError("halted")
        if tool not in (
            "execute_pose",
            "execute_robot_action",
            "execute_grasp_attempt",
            "place_on_support",
        ):
            raise ValueError("unsupported")
        req = args.copy()
        after = args.pop("after_operation", None)
        if tool == "execute_grasp_attempt" and set(args) != {"preview_id"}:
            raise ValueError("preview_id required")
        if tool == "execute_robot_action":
            validate(args, SCHEMA)
            json.dumps(args, allow_nan=False)
        if (
            self.ops
            and after != len(self.ops)
            or not self.ops
            and after not in (None, 0)
        ):
            raise ValueError("operation_identity")
        if args.get("snapshot_id") and args["snapshot_id"] != self.snap:
            raise ValueError("stale_snapshot")
        stage0 = len(self.stages)
        op = dict(
            observation_before=self.snap,
            operation_number=len(self.ops) + 1,
            attempt_id=uid(),
            tool=tool,
            intent=req,
            actual_before=self.get_robot_state(),
            status="started",
        )
        self.ops.append(op)
        start = fk(self.d)
        d = self.d
        try:
            if tool == "execute_pose":
                plan = self.plans.get(args["plan_id"])
                if (
                    not plan
                    or len(plan) != 4
                    or not isinstance(plan[1], int)
                    or plan[:2] != (self.snap, len(self.ops) - 1)
                ):
                    raise ValueError("stale_plan")
                if self.planner.payload and args["holding_state"] not in (
                    "candidate",
                    "holding",
                ):
                    raise ValueError("assessment_conflict")
                _, _, q, T = plan
                op["goal_tcp"] = T.tolist()
                self.move(q, d.ctrl[15], "absolute")
                if self.planner.payload:
                    self.step(1200)
                end = fk(d)
                op["error"] = dict(
                    distance_m=float(np.linalg.norm(end[:3, 3] - T[:3, 3])),
                    angle_rad=float(
                        Rot.from_matrix(end[:3, :3] @ T[:3, :3].T).magnitude()
                    ),
                )
                if (
                    op["error"]["distance_m"] > 0.003
                    or op["error"]["angle_rad"] > 0.025
                ):
                    raise ValueError("endpoint_error")
            elif tool == "place_on_support":
                if args.pop("snapshot_id") != self.snap:
                    raise ValueError("stale_snapshot")
                self.place(**args)
            elif tool == "execute_grasp_attempt":
                if self.planner.payload:
                    raise ValueError("loaded")
                if isinstance(self.plans[args["preview_id"]][1], int):
                    raise ValueError("wrong_plan_type")
                plan = self.plans.pop(args["preview_id"])
                sid, u, q, center = plan[:4]
                if sid != self.snap:
                    raise ValueError("stale")
                if len(plan) != 4:
                    if len(plan) != 5 or not hasattr(self, "enter_waypoints"):
                        raise ValueError("wrong_plan_type")
                    self.enter_waypoints(plan[4], u)
                self.move(u, 0.044, "approach")
                view = getattr(self,"view_plans",{}).get(args["preview_id"])
                if view is not None:
                    self.move(view,.044,"inspect")
                # An optional fresh surface estimate supplies a hypothesis,
                # never permission to descend. Require original wrist match,
                # binding, agreement, IK, and live contact guards below.
                update = getattr(self, "tracked_grasp_center", None)
                if update is not None:
                    center = update(center)
                fresh = self.get_robot_snapshot()
                visual = self.inspect_scene()
                op["alignment"] = dict(
                    snapshot_id=fresh["snapshot_id"], estimate=visual
                )
                # Optional open-hand reframe for a cropped view. A shifted
                # camera prediction cannot take the place of a fresh snapshot.
                reframe = getattr(self, "reframe_wrist", None)
                if not visual["d435"] and reframe and reframe(fresh["snapshot_id"]):
                    op["before_reframe"] = op.pop("alignment")
                    fresh = self.get_robot_snapshot()
                    visual = self.inspect_scene()
                    op["alignment"] = dict(snapshot_id=fresh["snapshot_id"], estimate=visual)
                # Wrist RGB-D must independently support the same target before descent.
                item = visual["d435"]
                if not item:
                    raise ValueError("wrist_visibility")
                if hasattr(self,"observe_alignment"):
                    self.observe_alignment(item)
                corr = np.array(item["top"]) - axes[:, 2] * getattr(self,"insertion",.010)
                # Only a previously declared approach hypothesis can be selected
                # here, after a fresh, owner-checked wrist capture. Preserve the
                # original residual check and physical writer for every policy.
                resolve = getattr(self, "inspected_reference", None)
                if resolve is not None:
                    center = resolve(center, item, q, fresh["snapshot_id"])
                if np.linalg.norm(corr - center) > 0.009:
                    raise ValueError("view_disagreement")
                goal = pose(corr, self.goal_R(q))
                q2 = self.planner.ik(goal, q)
                if q2 is None:
                    raise ValueError("alignment_ik")
                if update is not None:
                    u = self.tracked_lift(u, q2, goal, fresh["snapshot_id"])
                self.move(q2, 0.044, "alignment")
                self.arm_contact()
                self.move(q2, 0.012, "close")
                self.latch_guard()
                if d.qpos[16] < 0.016:
                    raise ValueError("closure_unconfirmed")
                self.move(u, 0.012, "lift")
                self.step(1200)
            else:
                validate(args, SCHEMA)
                a = args["assessment"]
                if args["action"] == "move_relative":
                    if self.planner.payload and a["holding_state"] not in (
                        "holding",
                        "candidate",
                    ):
                        raise ValueError("assessment_conflict")
                    T, q = self.solve(args)
                    op["goal_tcp"] = T.tolist()
                    self.move(q, d.ctrl[15], "relative")
                    measured = delta(start, fk(d), args["frame"])
                    err = residual(args, measured)
                    op.update(actual_delta=measured, error=err)
                    if err["distance_m"] > 0.003 or err["angle_rad"] > 0.025:
                        raise ValueError("endpoint_error")
                else:
                    cmd = args["gripper_command"]
                    if cmd == "close" and (
                        not a.get("ready_to_close") or a.get("concrete_blockers") != []
                    ):
                        raise ValueError("closure_not_ready")
                    if cmd == "open" and (
                        self.planner.payload
                        or a["holding_state"] != "empty"
                        or d.ctrl[15] < 0.02
                        and d.qpos[16] > 0.016
                    ):
                        raise ValueError("use release")
                    if cmd == "release" and (
                        not self.snap or a["holding_state"] == "unknown"
                    ):
                        raise ValueError("release_requires_observation")
                    if cmd == "release":
                        if self.planner.payload and a["holding_state"] != "holding":
                            raise ValueError("assessment_conflict")
                        self.release()
                    else:
                        if cmd == "close":
                            self.arm_contact()
                        self.move(
                            d.ctrl[8:15].copy(), 0.012 if cmd == "close" else 0.044, cmd
                        )
                        if cmd == "close":
                            self.latch_guard()
                    op["gripper_outcome"] = (
                        "closure_unconfirmed" if cmd == "close" else "opened"
                    )
            op["status"] = "completed"
        except (ValueError, KeyError) as exc:
            op.update(status="stopped", reason=str(exc))
            if tool == "place_on_support" and isinstance(exc, TransportSearchFailure):
                op["transport_search"] = exc.summary
        finally:
            op.update(
                partial=op["status"] == "stopped"
                and d.time > op["actual_before"]["sim_time"],
                refresh_required=True,
                stages=[x["label"] for x in self.stages[stage0:]],
                body=dict(
                    start_tcp=start.tolist(),
                    end_tcp=fk(d).tolist(),
                    slide_m=float(d.qpos[16]),
                    stage_errors=[x.get("residual") for x in self.stages[stage0:]],
                ),
                actual_base=delta(start, fk(d), "base"),
                halted=self.locked,
            )
            self.snap = None
            self.plans.clear()
            op["actual_after"] = self.get_robot_state()
            if self.cfg.get("window04"):
                from timing04 import instant

                if not hasattr(self, "ends"):
                    self.ends = []
                self.ends.append(instant(self))
        return op

    def goal_R(self, q):
        d = self.planner.test
        d.qpos[9:16] = q
        mj.mj_kinematics(self.m, d)
        return fk(d)[:3, :3]
