#!/usr/bin/env python3
from __future__ import annotations

import argparse
from datetime import datetime
import json
import math
import shlex
import subprocess
import sys
import traceback
from pathlib import Path

import numpy as np
import yaml
from scipy.spatial.transform import Rotation


REPO_ROOT = Path(__file__).resolve().parents[1]
OPENARM_WS = Path("/home/yjd/openarm_ws")
ACTIVATE = OPENARM_WS / "scripts" / "activate_openarm_ws.sh"
TABLE_HELPER = OPENARM_WS / "src" / "openarm_teleop" / "script" / "add_table_scene.py"
ESTIMATE_SCRIPT = REPO_ROOT / "scripts" / "estimate_block_pointcloud.py"
TEACHING_TCP_SCRIPT = REPO_ROOT / "scripts" / "teaching_point_tcp.py"
TEMPLATE_IK_SCRIPT = REPO_ROOT / "scripts" / "visual_template_joint_target.py"
SLOW_GRIPPER_SCRIPT = REPO_ROOT / "scripts" / "slow_gripper_action.py"
SEND_JOINT_TARGET = OPENARM_WS / "src" / "openarm_teleop" / "script" / "send_joint_target.py"
DEFAULT_CONFIG = REPO_ROOT / "config" / "pointcloud_grasp.yaml"
DEFAULT_RAW_OUTPUT = Path("/tmp/openarm_block_pointcloud_guided.json")
DEFAULT_TRIAL_LOG_DIR = REPO_ROOT / "logs" / "pointcloud_guided_grasp"


def load_yaml(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def now_stamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S_%f")


def jsonable_args(args: argparse.Namespace) -> dict:
    data = vars(args).copy()
    for key, value in list(data.items()):
        if isinstance(value, Path):
            data[key] = str(value)
    return data


def save_trial_log(trial: dict, path: Path | None) -> None:
    if path is None:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(trial, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def ros_cmd(parts: list[str]) -> str:
    return f"source {shlex.quote(str(ACTIVATE))} >/dev/null && " + " ".join(shlex.quote(p) for p in parts)


def run_ros(parts: list[str], *, dry_run: bool) -> None:
    shell_cmd = ros_cmd(parts)
    print(f"$ {shell_cmd}")
    if dry_run:
        return
    subprocess.run(["bash", "-lc", shell_cmd], check=True, cwd=REPO_ROOT)


def run_capture_python(parts: list[str]) -> subprocess.CompletedProcess[str]:
    shell_cmd = ros_cmd(parts)
    return subprocess.run(
        ["bash", "-lc", shell_cmd],
        check=True,
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )


def controller_is_active(controller_name: str) -> bool:
    result = subprocess.run(
        ["bash", "-lc", ros_cmd(["ros2", "control", "list_controllers"])],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        return False
    for line in result.stdout.splitlines():
        cleaned = line.replace("\x1b[92m", "").replace("\x1b[0m", "")
        fields = cleaned.split()
        if fields and fields[0] == controller_name and "active" in fields:
            return True
    return False


def estimate_center(args: argparse.Namespace) -> list[float]:
    if args.mock_center:
        return [float(v) for v in args.mock_center]
    output = Path(args.raw_output)
    cmd = [
        sys.executable,
        str(ESTIMATE_SCRIPT),
        "--block",
        args.block,
        "--num-frames",
        str(args.num_frames),
        "--samples",
        str(args.samples),
        "--sample-period",
        str(args.sample_period),
        "--output",
        str(output),
    ]
    subprocess.run(cmd, check=True, cwd=REPO_ROOT)
    payload = json.loads(output.read_text(encoding="utf-8"))
    center = (payload.get("summary") or {}).get("center_median_xyz")
    if center is None or len(center) != 3:
        raise RuntimeError("Pointcloud estimator did not produce summary.center_median_xyz")
    return [float(v) for v in center]


def read_template_pose(point_name: str, arm_side: str, target_link: str) -> dict:
    result = run_capture_python(
        [
            "/usr/bin/python3",
            str(TEACHING_TCP_SCRIPT),
            "--arm-side",
            arm_side,
            "--point-name",
            point_name,
            "--target-link",
            target_link,
        ]
    )
    payload = json.loads(result.stdout)
    return payload


def read_template_tcp(point_name: str, arm_side: str, target_link: str) -> list[float]:
    payload = read_template_pose(point_name, arm_side, target_link)
    return [float(v) for v in payload["translation_xyz"]]


def read_current_joints(arm_side: str) -> list[float]:
    result = run_capture_python(
        [
            "/usr/bin/python3",
            str(REPO_ROOT / "scripts" / "read_current_joint_state.py"),
            "--arm-side",
            arm_side,
            "--timeout-sec",
            "3.0",
        ]
    )
    payload = json.loads(result.stdout)
    return [float(v) for v in payload["joints"]]


def verify_reached(point_name: str, target_joints: list[float], args: argparse.Namespace) -> None:
    current = read_current_joints(args.arm_side)
    errors = [abs(float(a) - float(b)) for a, b in zip(current, target_joints)]
    max_error = max(errors)
    max_error_deg = math.degrees(max_error)
    error_deg = [math.degrees(v) for v in errors]
    current_deg = [math.degrees(float(v)) for v in current]
    target_deg = [math.degrees(float(v)) for v in target_joints]
    print(
        f"verify {point_name}: max_joint_error={max_error_deg:.2f}deg "
        f"(limit={args.verify_joint_tolerance_deg:.2f}deg)"
    )
    print(
        "verify "
        f"{point_name}: target_deg={[round(v, 1) for v in target_deg]} "
        f"current_deg={[round(v, 1) for v in current_deg]} "
        f"error_deg={[round(v, 2) for v in error_deg]}"
    )
    if max_error_deg > float(args.verify_joint_tolerance_deg):
        raise RuntimeError(
            f"{point_name} did not reach commanded joint target: "
            f"max_joint_error={max_error_deg:.2f}deg"
        )


def apply_table(remove: bool, dry_run: bool) -> None:
    parts = [
        "/usr/bin/python3",
        str(TABLE_HELPER),
        "--frame-id",
        "openarm_body_link0",
        "--object-id",
        "front_table",
    ]
    if remove:
        parts.append("--remove")
    else:
        parts.extend(
            [
                "--length",
                "0.70",
                "--width",
                "0.85",
                "--height",
                "0.31",
                "--front-offset-x",
                "0.12",
                "--center-y",
                "0.0",
                "--floor-z",
                "0.0",
            ]
        )
    run_ros(parts, dry_run=dry_run)


def move_template_tcp(
    point_name: str,
    target_xyz: list[float],
    args: argparse.Namespace,
    *,
    duration: float,
    dry_run: bool,
) -> None:
    solution_path = Path(f"/tmp/openarm_guided_{point_name}_solution.json")
    parts = [
        "/usr/bin/python3",
        str(TEMPLATE_IK_SCRIPT),
        "--arm-side",
        args.arm_side,
        "--template-point",
        point_name,
        "--target-link",
        args.target_link,
        "--x",
        f"{target_xyz[0]:.6f}",
        "--y",
        f"{target_xyz[1]:.6f}",
        "--z",
        f"{target_xyz[2]:.6f}",
        "--move-duration",
        f"{duration:.2f}",
        "--settle-time",
        "3.0",
        "--position-weight",
        "45.0",
        "--orientation-weight",
        "3.0",
        "--regularization-weight",
        "0.8",
        "--max-template-delta-deg",
        f"{args.max_template_delta_deg:.2f}",
        "--output-json",
        str(solution_path),
    ]
    if args.execute_real and args.execution_mode == "stream":
        parts.append("--skip-moveit-plan-check")
    if args.execute_real and args.execution_mode == "action":
        parts.append("--execute")
    run_ros(parts, dry_run=dry_run)
    if args.execute_real and not args.dry_run and args.execution_mode == "stream":
        if dry_run:
            return
        payload = json.loads(solution_path.read_text(encoding="utf-8"))
        joints = [float(v) for v in payload["solved_joints_rad"]]
        stream_parts = [
            "/usr/bin/python3",
            str(SEND_JOINT_TARGET),
            "--arm-side",
            args.arm_side,
            "--joints",
            *[f"{v:.12f}" for v in joints],
            "--publish-hz",
            f"{args.stream_hz:.1f}",
            "--move-duration",
            f"{duration:.2f}",
            "--settle-time",
            f"{args.stream_settle_time:.2f}",
        ]
        run_ros(stream_parts, dry_run=False)
        for attempt in range(int(args.verify_retries) + 1):
            try:
                verify_reached(point_name, joints, args)
                break
            except RuntimeError:
                if attempt >= int(args.verify_retries):
                    raise
                print(
                    f"verify {point_name}: target not reached, resending target "
                    f"({attempt + 1}/{args.verify_retries})"
                )
                retry_parts = list(stream_parts)
                retry_parts[retry_parts.index("--move-duration") + 1] = f"{args.verify_retry_duration:.2f}"
                retry_parts[retry_parts.index("--settle-time") + 1] = f"{max(args.stream_settle_time, 3.0):.2f}"
                run_ros(retry_parts, dry_run=False)


def gripper(
    arm_side: str,
    position: float,
    effort: float,
    duration: float,
    steps: int,
    stop_on_stall: bool,
    dry_run: bool,
) -> None:
    parts = [
        "/usr/bin/python3",
        str(SLOW_GRIPPER_SCRIPT),
        "--arm-side",
        arm_side,
        "--target-position",
        f"{position:.4f}",
        "--max-effort",
        f"{effort:.2f}",
        "--duration",
        f"{duration:.2f}",
        "--steps",
        str(steps),
        "--settle-time",
        "0.03",
        "--stop-on-stall" if stop_on_stall else "--no-stop-on-stall",
    ]
    run_ros(parts, dry_run=dry_run)


def shifted(template_tcp: list[float], delta: list[float], use_z: bool) -> list[float]:
    return [
        float(template_tcp[0]) + float(delta[0]),
        float(template_tcp[1]) + float(delta[1]),
        float(template_tcp[2]) + (float(delta[2]) if use_z else 0.0),
    ]


def tcp_bias_in_base(template_pose: dict, args: argparse.Namespace) -> list[float]:
    local_bias = np.asarray([args.tcp_bias_x, args.tcp_bias_y, args.tcp_bias_z], dtype=np.float64)
    if float(np.linalg.norm(local_bias)) == 0.0:
        return [0.0, 0.0, 0.0]
    rotation = Rotation.from_quat(template_pose["quaternion_xyzw"]).as_matrix()
    return [float(v) for v in rotation @ local_bias]


def apply_target_bias(target: list[float], template_pose: dict, args: argparse.Namespace) -> list[float]:
    tcp_bias = tcp_bias_in_base(template_pose, args)
    return [
        float(target[0]) + float(args.target_bias_x) + tcp_bias[0],
        float(target[1]) + float(args.target_bias_y) + tcp_bias[1],
        float(target[2]) + float(args.target_bias_z) + tcp_bias[2],
    ]


def apply_config_defaults(args: argparse.Namespace, cfg: dict) -> None:
    target_bias = cfg.get("target_bias_xyz_m")
    cli_bias = [args.target_bias_x, args.target_bias_y, args.target_bias_z]
    if any(value is not None for value in cli_bias):
        args.target_bias_x = 0.0 if args.target_bias_x is None else float(args.target_bias_x)
        args.target_bias_y = 0.0 if args.target_bias_y is None else float(args.target_bias_y)
        args.target_bias_z = 0.0 if args.target_bias_z is None else float(args.target_bias_z)
    elif isinstance(target_bias, list) and len(target_bias) == 3:
        args.target_bias_x = float(target_bias[0])
        args.target_bias_y = float(target_bias[1])
        args.target_bias_z = float(target_bias[2])
    else:
        args.target_bias_x = 0.0
        args.target_bias_y = 0.0
        args.target_bias_z = 0.0


def build_targets(
    delta: list[float],
    args: argparse.Namespace,
    pregrasp_high_pose: dict,
    pregrasp_pose: dict,
    lift_pose: dict,
) -> dict[str, list[float]]:
    pregrasp_high = apply_target_bias(
        shifted(pregrasp_high_pose["translation_xyz"], delta, args.use_z_offset),
        pregrasp_high_pose,
        args,
    )
    pregrasp = apply_target_bias(
        shifted(pregrasp_pose["translation_xyz"], delta, args.use_z_offset),
        pregrasp_pose,
        args,
    )
    lift = apply_target_bias(
        shifted(lift_pose["translation_xyz"], delta, args.use_z_offset),
        lift_pose,
        args,
    )
    if args.align_high_xy_to_pregrasp:
        # Prevent lateral motion during descent: first align above the grasp point, then move down.
        pregrasp_high[0] = pregrasp[0]
        pregrasp_high[1] = pregrasp[1]
    return {
        "pregrasp_high": pregrasp_high,
        "pregrasp": pregrasp,
        "lift": lift,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Pointcloud-guided grasp v1: use 3D block offset from a calibrated successful "
            "grasp to shift pregrasp/high/lift TCP templates."
        )
    )
    parser.add_argument("--block", default="red_block")
    parser.add_argument("--arm-side", choices=["right", "left"], default="right")
    parser.add_argument("--target-link", default="openarm_right_hand_tcp")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--raw-output", type=Path, default=DEFAULT_RAW_OUTPUT)
    parser.add_argument("--num-frames", type=int, default=8)
    parser.add_argument("--samples", type=int, default=5)
    parser.add_argument("--sample-period", type=float, default=0.20)
    parser.add_argument("--max-xy-offset", type=float, default=0.035)
    parser.add_argument("--max-z-offset", type=float, default=0.020)
    parser.add_argument("--use-z-offset", action="store_true")
    parser.add_argument("--target-bias-x", type=float, default=None)
    parser.add_argument("--target-bias-y", type=float, default=None)
    parser.add_argument("--target-bias-z", type=float, default=None)
    parser.add_argument("--tcp-bias-x", type=float, default=0.0)
    parser.add_argument("--tcp-bias-y", type=float, default=0.0)
    parser.add_argument("--tcp-bias-z", type=float, default=-0.005)
    parser.add_argument("--align-high-xy-to-pregrasp", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--max-template-delta-deg", type=float, default=24.0)
    parser.add_argument("--execution-mode", choices=["action", "stream"], default="action")
    parser.add_argument("--stream-hz", type=float, default=50.0)
    parser.add_argument("--stream-settle-time", type=float, default=2.0)
    parser.add_argument("--verify-joint-tolerance-deg", type=float, default=5.0)
    parser.add_argument("--verify-retries", type=int, default=1)
    parser.add_argument("--verify-retry-duration", type=float, default=8.0)
    parser.add_argument("--redetect-after-high", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--redetect-max-correction", type=float, default=0.025)
    parser.add_argument("--open-position", type=float, default=0.0300)
    parser.add_argument("--open-effort", type=float, default=3.0)
    parser.add_argument("--open-duration", type=float, default=4.0)
    parser.add_argument("--open-steps", type=int, default=20)
    parser.add_argument("--close-position", type=float, default=0.0060)
    parser.add_argument("--close-effort", type=float, default=1.5)
    parser.add_argument("--close-duration", type=float, default=6.0)
    parser.add_argument("--close-steps", type=int, default=24)
    parser.add_argument(
        "--skip-table-scene",
        action="store_true",
        help="Skip MoveIt planning-scene table updates. Useful when running stream mode without MoveIt.",
    )
    parser.add_argument(
        "--stop-before-close",
        action="store_true",
        help="Move to pregrasp and stop before closing the gripper. Useful for measuring grasp-center bias.",
    )
    parser.add_argument(
        "--stop-after-high",
        action="store_true",
        help="Move to pregrasp_high and stop before descending to pregrasp.",
    )
    parser.add_argument(
        "--lift-only",
        action="store_true",
        help="Only move to the computed lift target. Do not open/close the gripper or visit pregrasp.",
    )
    parser.add_argument("--mock-center", type=float, nargs=3)
    parser.add_argument("--trial-log-dir", type=Path, default=DEFAULT_TRIAL_LOG_DIR)
    parser.add_argument("--trial-note", default="")
    parser.add_argument("--execute-real", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--manual-confirm", action=argparse.BooleanOptionalAction, default=True)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    trial_id = now_stamp()
    trial_log_path = Path(args.trial_log_dir) / f"{trial_id}_{args.block}.json"
    trial: dict = {
        "trial_id": trial_id,
        "script": str(Path(__file__).resolve()),
        "status": "started",
        "started_at": datetime.now().isoformat(timespec="seconds"),
        "finished_at": None,
        "args": jsonable_args(args),
        "note": args.trial_note,
        "phases": [],
    }

    def mark_phase(name: str, status: str, **details: object) -> None:
        entry = {
            "name": name,
            "status": status,
            "time": datetime.now().isoformat(timespec="seconds"),
        }
        entry.update(details)
        trial["phases"].append(entry)

    if not args.config.exists():
        print(f"Missing pointcloud grasp config: {args.config}", file=sys.stderr)
        return 2
    cfg = load_yaml(args.config).get("pointcloud_grasp") or {}
    apply_config_defaults(args, cfg)
    reference = cfg.get("center_base_xyz")
    if reference is None or len(reference) != 3:
        print(f"Invalid pointcloud grasp config: {args.config}", file=sys.stderr)
        return 2

    center = estimate_center(args)
    delta = [float(center[i]) - float(reference[i]) for i in range(3)]
    xy_norm = (delta[0] ** 2 + delta[1] ** 2) ** 0.5
    gate = {
        "block": args.block,
        "center_xyz": [round(v, 5) for v in center],
        "reference_xyz": [round(float(v), 5) for v in reference],
        "template_shift_cm": [round(v * 100.0, 2) for v in delta],
        "xy_shift_cm": round(xy_norm * 100.0, 2),
        "max_xy_shift_cm": round(args.max_xy_offset * 100.0, 2),
        "max_z_shift_cm": round(args.max_z_offset * 100.0, 2),
        "use_z_offset": bool(args.use_z_offset),
        "target_bias_cm": [
            round(args.target_bias_x * 100.0, 2),
            round(args.target_bias_y * 100.0, 2),
            round(args.target_bias_z * 100.0, 2),
        ],
        "tcp_bias_cm": [
            round(args.tcp_bias_x * 100.0, 2),
            round(args.tcp_bias_y * 100.0, 2),
            round(args.tcp_bias_z * 100.0, 2),
        ],
    }
    print("guided pointcloud target:", json.dumps(gate, ensure_ascii=False))
    trial["initial_detection"] = gate
    if xy_norm > args.max_xy_offset or abs(delta[2]) > args.max_z_offset:
        print("Block offset is outside the conservative guided-grasp workspace. Move it closer or increase limits.")
        trial["status"] = "gated_out"
        trial["finished_at"] = datetime.now().isoformat(timespec="seconds")
        save_trial_log(trial, trial_log_path)
        print(f"trial log: {trial_log_path}")
        return 1
    if not args.execute_real and not args.dry_run:
        print("Plan-only mode: will check MoveIt plans only. Gripper commands are skipped.")

    pregrasp_high_pose = read_template_pose("pregrasp_high", args.arm_side, args.target_link)
    pregrasp_pose = read_template_pose("pregrasp", args.arm_side, args.target_link)
    lift_pose = read_template_pose("lift", args.arm_side, args.target_link)
    targets = build_targets(delta, args, pregrasp_high_pose, pregrasp_pose, lift_pose)
    print("guided tcp targets:", json.dumps({k: [round(v, 4) for v in val] for k, val in targets.items()}))
    trial["template_poses"] = {
        "pregrasp_high": pregrasp_high_pose,
        "pregrasp": pregrasp_pose,
        "lift": lift_pose,
    }
    trial["targets"] = targets

    if args.execute_real and args.manual_confirm:
        answer = input("Execute pointcloud-guided grasp? [y/N]: ").strip().lower()
        if answer not in {"y", "yes"}:
            print("Manual confirmation rejected.")
            trial["status"] = "manual_rejected"
            trial["finished_at"] = datetime.now().isoformat(timespec="seconds")
            save_trial_log(trial, trial_log_path)
            print(f"trial log: {trial_log_path}")
            return 1

    if args.execute_real and not args.dry_run and args.execution_mode == "stream":
        controller_name = f"{args.arm_side}_forward_position_controller"
        if not controller_is_active(controller_name):
            print(
                f"{controller_name} is not active. Restart bringup with "
                "robot_controller:=forward_position_controller before using --execution-mode stream.",
                file=sys.stderr,
            )
            return 2

    dry_run = bool(args.dry_run)
    plan_only = not args.execute_real and not args.dry_run
    table_removed = False
    try:
        if args.skip_table_scene:
            mark_phase("add_table", "skipped", reason="skip_table_scene")
        else:
            mark_phase("add_table", "started")
            apply_table(remove=False, dry_run=dry_run)
            mark_phase("add_table", "success")
        if args.lift_only:
            if args.skip_table_scene:
                mark_phase("remove_table_for_lift", "skipped", reason="skip_table_scene")
            else:
                mark_phase("remove_table_for_lift", "started")
                apply_table(remove=True, dry_run=dry_run)
                table_removed = True
                mark_phase("remove_table_for_lift", "success")
            mark_phase("move_lift", "started", target_xyz=targets["lift"])
            move_template_tcp("lift", targets["lift"], args, duration=16.0, dry_run=dry_run)
            mark_phase("move_lift", "success")
            trial["status"] = "lift_only_complete"
            trial["finished_at"] = datetime.now().isoformat(timespec="seconds")
            save_trial_log(trial, trial_log_path)
            print(f"trial log: {trial_log_path}")
            return 0
        if not plan_only:
            mark_phase("open_gripper", "started")
            gripper(
                args.arm_side,
                args.open_position,
                args.open_effort,
                args.open_duration,
                args.open_steps,
                stop_on_stall=False,
                dry_run=dry_run,
            )
            mark_phase("open_gripper", "success")
        mark_phase("move_pregrasp_high", "started", target_xyz=targets["pregrasp_high"])
        move_template_tcp("pregrasp_high", targets["pregrasp_high"], args, duration=18.0, dry_run=dry_run)
        mark_phase("move_pregrasp_high", "success")

        if args.stop_after_high:
            print("Stopped at pregrasp_high before descending. Inspect block position relative to the two fingers.")
            trial["status"] = "stopped_after_high"
            trial["finished_at"] = datetime.now().isoformat(timespec="seconds")
            save_trial_log(trial, trial_log_path)
            print(f"trial log: {trial_log_path}")
            return 0

        if args.redetect_after_high and not dry_run:
            mark_phase("redetect_after_high", "started")
            corrected_center = estimate_center(args)
            corrected_delta = [float(corrected_center[i]) - float(reference[i]) for i in range(3)]
            correction_xy = (
                (corrected_delta[0] - delta[0]) ** 2 + (corrected_delta[1] - delta[1]) ** 2
            ) ** 0.5
            corrected_xy_norm = (corrected_delta[0] ** 2 + corrected_delta[1] ** 2) ** 0.5
            print(
                "redetect after high:",
                json.dumps(
                    {
                        "center_xyz": [round(v, 5) for v in corrected_center],
                        "template_shift_cm": [round(v * 100.0, 2) for v in corrected_delta],
                        "correction_cm": [
                            round((corrected_delta[0] - delta[0]) * 100.0, 2),
                            round((corrected_delta[1] - delta[1]) * 100.0, 2),
                            round((corrected_delta[2] - delta[2]) * 100.0, 2),
                        ],
                        "correction_xy_cm": round(correction_xy * 100.0, 2),
                    },
                    ensure_ascii=False,
                ),
            )
            trial["redetect_after_high"] = {
                "center_xyz": corrected_center,
                "template_shift_m": corrected_delta,
                "correction_m": [
                    corrected_delta[0] - delta[0],
                    corrected_delta[1] - delta[1],
                    corrected_delta[2] - delta[2],
                ],
                "correction_xy_m": correction_xy,
            }
            if corrected_xy_norm <= args.max_xy_offset and abs(corrected_delta[2]) <= args.max_z_offset:
                if correction_xy <= args.redetect_max_correction:
                    delta = corrected_delta
                    targets = build_targets(delta, args, pregrasp_high_pose, pregrasp_pose, lift_pose)
                    trial["targets_after_redetect"] = targets
                    print(
                        "updated tcp targets after redetect:",
                        json.dumps({k: [round(v, 4) for v in val] for k, val in targets.items()}),
                    )
                else:
                    print(
                        f"WARNING: redetect correction {correction_xy * 100.0:.1f}cm is large; "
                        "keeping initial target to avoid chasing an occlusion artifact.",
                        file=sys.stderr,
                    )
            else:
                print("WARNING: redetect target is outside workspace; keeping initial target.", file=sys.stderr)
            mark_phase("redetect_after_high", "success")

        mark_phase("move_pregrasp", "started", target_xyz=targets["pregrasp"])
        move_template_tcp("pregrasp", targets["pregrasp"], args, duration=16.0, dry_run=dry_run)
        mark_phase("move_pregrasp", "success")
        if args.stop_before_close:
            print("Stopped at pregrasp before closing. Inspect block position relative to the two fingers.")
            trial["status"] = "stopped_before_close"
            trial["finished_at"] = datetime.now().isoformat(timespec="seconds")
            save_trial_log(trial, trial_log_path)
            print(f"trial log: {trial_log_path}")
            return 0
        if not plan_only:
            mark_phase("close_gripper", "started")
            gripper(
                args.arm_side,
                args.close_position,
                args.close_effort,
                args.close_duration,
                args.close_steps,
                stop_on_stall=True,
                dry_run=dry_run,
            )
            mark_phase("close_gripper", "success")
        if args.skip_table_scene:
            mark_phase("remove_table_for_lift", "skipped", reason="skip_table_scene")
        else:
            mark_phase("remove_table_for_lift", "started")
            apply_table(remove=True, dry_run=dry_run)
            table_removed = True
            mark_phase("remove_table_for_lift", "success")
        mark_phase("move_lift", "started", target_xyz=targets["lift"])
        move_template_tcp("lift", targets["lift"], args, duration=16.0, dry_run=dry_run)
        mark_phase("move_lift", "success")
        if args.skip_table_scene:
            mark_phase("restore_table", "skipped", reason="skip_table_scene")
        else:
            mark_phase("restore_table", "started")
            apply_table(remove=False, dry_run=dry_run)
            table_removed = False
            mark_phase("restore_table", "success")
        trial["status"] = "success"
    except Exception as exc:
        trial["status"] = "failed"
        trial["error"] = {
            "type": type(exc).__name__,
            "message": str(exc),
            "traceback": traceback.format_exc(),
        }
        save_trial_log(trial, trial_log_path)
        print(f"trial log: {trial_log_path}")
        raise
    finally:
        if table_removed and not dry_run:
            try:
                apply_table(remove=False, dry_run=False)
            except subprocess.CalledProcessError:
                print("WARNING: failed to restore front_table after failure.", file=sys.stderr)
        trial["finished_at"] = datetime.now().isoformat(timespec="seconds")
        if trial.get("status") == "started":
            trial["status"] = "finished"
        save_trial_log(trial, trial_log_path)

    print("Pointcloud-guided grasp sequence complete.")
    print(f"trial log: {trial_log_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
