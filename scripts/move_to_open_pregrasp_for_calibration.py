#!/usr/bin/env python3
from __future__ import annotations

import argparse
import shlex
import subprocess
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
OPENARM_WS = Path("/home/yjd/openarm_ws")
ACTIVATE = OPENARM_WS / "scripts" / "activate_openarm_ws.sh"
TABLE_HELPER = OPENARM_WS / "src" / "openarm_teleop" / "script" / "add_table_scene.py"


def ros_cmd(parts: list[str]) -> str:
    return f"source {shlex.quote(str(ACTIVATE))} >/dev/null && " + " ".join(shlex.quote(p) for p in parts)


def run(parts: list[str], dry_run: bool) -> None:
    shell_cmd = ros_cmd(parts)
    print(f"\n$ {shell_cmd}")
    if dry_run:
        return
    subprocess.run(["bash", "-lc", shell_cmd], check=True, cwd=REPO_ROOT)


def apply_table(dry_run: bool) -> None:
    run(
        [
            "/usr/bin/python3",
            str(TABLE_HELPER),
            "--frame-id",
            "openarm_body_link0",
            "--object-id",
            "front_table",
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
        ],
        dry_run,
    )


def execute_point(point_name: str, duration: float, dry_run: bool) -> None:
    run(
        [
            "/usr/bin/python3",
            str(REPO_ROOT / "scripts" / "execute_teaching_point.py"),
            "--arm-side",
            "right",
            "--point-name",
            point_name,
            "--duration",
            f"{duration:.2f}",
            "--start-hold",
            "2.0",
            "--settle-time",
            "2.0",
            "--execute",
        ],
        dry_run,
    )


def open_gripper(dry_run: bool) -> None:
    run(
        [
            "/usr/bin/python3",
            str(REPO_ROOT / "scripts" / "slow_gripper_action.py"),
            "--arm-side",
            "right",
            "--target-position",
            "0.0170",
            "--max-effort",
            "3.0",
            "--duration",
            "3.0",
            "--steps",
            "15",
            "--settle-time",
            "0.03",
            "--no-stop-on-stall",
        ],
        dry_run,
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Move to open pregrasp and stop for grasp-center calibration.")
    parser.add_argument("--execute-real", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--start-from-current", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    dry_run = bool(args.dry_run)
    if not args.execute_real and not dry_run:
        print("Refusing to move without --execute-real. Use --dry-run to preview.")
        return 2
    apply_table(dry_run)
    if not args.start_from_current:
        execute_point("clearance_high", 12.0, dry_run)
    open_gripper(dry_run)
    execute_point("pregrasp_high", 10.0, dry_run)
    execute_point("pregrasp", 10.0, dry_run)
    print(
        "\nStopped at open pregrasp. Put block between fingers, then run "
        "calibrate_pointcloud_grasp_center.py."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
