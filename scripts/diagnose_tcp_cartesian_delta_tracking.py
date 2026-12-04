#!/usr/bin/env python3
from __future__ import annotations

import argparse
from datetime import datetime
import json
import math
import shlex
import subprocess
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
OPENARM_WS = Path("/home/yjd/openarm_ws")
ACTIVATE = OPENARM_WS / "scripts" / "activate_openarm_ws.sh"


def run_ros(parts: list[str], *, check: bool = False) -> subprocess.CompletedProcess:
    shell_cmd = f"source {shlex.quote(str(ACTIVATE))} >/dev/null && {' '.join(shlex.quote(str(p)) for p in parts)}"
    return subprocess.run(["bash", "-lc", shell_cmd], cwd=REPO_ROOT, capture_output=True, text=True, check=check)


def read_tf(arm_side: str) -> list[float]:
    result = run_ros(
        [
            "/usr/bin/python3",
            REPO_ROOT / "scripts" / "read_tf_pose.py",
            "--base-frame",
            "openarm_body_link0",
            "--target-link",
            f"openarm_{arm_side}_hand_tcp",
            "--timeout",
            "3.0",
        ],
        check=True,
    )
    payload = json.loads(result.stdout)
    return [float(v) for v in payload["translation_xyz"]]


def execute_delta(args: argparse.Namespace, dx: float, dy: float, dz: float) -> subprocess.CompletedProcess:
    return run_ros(
        [
            "/usr/bin/python3",
            REPO_ROOT / "scripts" / "move_tcp_cartesian_delta.py",
            "--arm-side",
            args.arm_side,
            "--dx",
            f"{dx:.6f}",
            "--dy",
            f"{dy:.6f}",
            "--dz",
            f"{dz:.6f}",
            "--max-delta-m",
            f"{args.max_delta_m:.4f}",
            "--max-step",
            f"{args.max_step:.4f}",
            "--min-fraction",
            f"{args.min_fraction:.3f}",
            "--speed",
            f"{args.speed:.3f}",
            "--joint-tolerance",
            f"{args.joint_tolerance:.4f}",
            "--tcp-tolerance",
            f"{args.tcp_tolerance:.4f}",
            "--execute",
            "--allow-execute",
        ],
        check=False,
    )


def norm(values: list[float]) -> float:
    return math.sqrt(sum(v * v for v in values))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Diagnose real TCP tracking for small Cartesian base-frame deltas.")
    parser.add_argument("--arm-side", choices=["right", "left"], default="right")
    parser.add_argument("--delta-mm", type=float, default=10.0)
    parser.add_argument("--max-delta-m", type=float, default=0.015)
    parser.add_argument("--max-step", type=float, default=0.002)
    parser.add_argument("--min-fraction", type=float, default=0.99)
    parser.add_argument("--speed", type=float, default=0.05)
    parser.add_argument("--joint-tolerance", type=float, default=0.035)
    parser.add_argument("--tcp-tolerance", type=float, default=0.012)
    parser.add_argument(
        "--output",
        type=Path,
        default=REPO_ROOT / "logs" / "tcp_delta_tracking_latest.json",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    delta = float(args.delta_mm) / 1000.0
    sequence = [
        ("plus_x", [delta, 0.0, 0.0]),
        ("minus_x", [-delta, 0.0, 0.0]),
        ("plus_y", [0.0, delta, 0.0]),
        ("minus_y", [0.0, -delta, 0.0]),
    ]
    run = {
        "stage": "tcp_cartesian_delta_tracking_diagnosis",
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "arm_side": args.arm_side,
        "delta_mm": float(args.delta_mm),
        "steps": [],
    }
    overall_ok = True
    for name, command_delta in sequence:
        before = read_tf(args.arm_side)
        result = execute_delta(args, *command_delta)
        after = read_tf(args.arm_side)
        actual_delta = [after[i] - before[i] for i in range(3)]
        error = [actual_delta[i] - command_delta[i] for i in range(3)]
        step = {
            "name": name,
            "command_delta_m": command_delta,
            "before_xyz": before,
            "after_xyz": after,
            "actual_delta_m": actual_delta,
            "error_m": error,
            "actual_norm_m": norm(actual_delta),
            "error_norm_m": norm(error),
            "returncode": int(result.returncode),
            "stdout_tail": result.stdout[-2500:],
            "stderr_tail": result.stderr[-2500:],
        }
        run["steps"].append(step)
        ok = result.returncode == 0 and step["error_norm_m"] <= args.tcp_tolerance
        overall_ok = overall_ok and ok
        print(
            f"{name}: cmd_mm={[round(v*1000,2) for v in command_delta]} "
            f"actual_mm={[round(v*1000,2) for v in actual_delta]} "
            f"err_mm={step['error_norm_m']*1000:.2f} rc={result.returncode}",
            flush=True,
        )
    run["overall_ok"] = bool(overall_ok)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(run, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"saved: {args.output}")
    return 0 if overall_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
