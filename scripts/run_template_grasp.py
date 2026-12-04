#!/usr/bin/env python3
from __future__ import annotations

import argparse
import shlex
import subprocess
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
OPENARM_WS = Path("/home/yjd/openarm_ws")
ACTIVATE = OPENARM_WS / "scripts" / "activate_openarm_ws.sh"
TABLE_HELPER = OPENARM_WS / "src" / "openarm_teleop" / "script" / "add_table_scene.py"


def ros_cmd(parts: list[str]) -> str:
    return f"source {shlex.quote(str(ACTIVATE))} >/dev/null && " + " ".join(shlex.quote(p) for p in parts)


def run(parts: list[str], *, dry_run: bool) -> None:
    shell_cmd = ros_cmd(parts)
    print(f"\n$ {shell_cmd}")
    if dry_run:
        return
    subprocess.run(["bash", "-lc", shell_cmd], check=True, cwd=REPO_ROOT)


def apply_table(remove: bool, *, dry_run: bool) -> None:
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
    run(parts, dry_run=dry_run)


def execute_point(point_name: str, duration: float, *, execute: bool, dry_run: bool) -> None:
    parts = [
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
    ]
    if execute:
        parts.append("--execute")
    run(parts, dry_run=dry_run)


def gripper(
    position: float,
    effort: float,
    duration: float,
    steps: int,
    *,
    dry_run: bool,
    stop_on_stall: bool = True,
) -> None:
    parts = [
        "/usr/bin/python3",
        str(REPO_ROOT / "scripts" / "slow_gripper_action.py"),
        "--arm-side",
        "right",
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
    ]
    parts.append("--stop-on-stall" if stop_on_stall else "--no-stop-on-stall")
    run(parts, dry_run=dry_run)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Execute the validated right-arm template grasp sequence."
    )
    parser.add_argument("--execute-real", action="store_true", help="Actually move the real robot.")
    parser.add_argument("--dry-run", action="store_true", help="Print commands only.")
    parser.add_argument(
        "--start-from-current",
        action="store_true",
        help="Skip clearance_high and start from the current arm pose.",
    )
    parser.add_argument("--close-position", type=float, default=-0.02)
    parser.add_argument("--close-effort", type=float, default=3.0)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.dry_run:
        dry_run = True
    else:
        dry_run = False
    if not args.execute_real and not dry_run:
        print("Refusing to move the real robot without --execute-real. Use --dry-run to preview.")
        return 2

    execute = bool(args.execute_real)
    print("Template grasp sequence:")
    print("  table on -> clearance_high -> open gripper -> pregrasp_high -> pregrasp")
    print("  slow close gripper -> remove table -> lift -> restore table")

    table_removed = False
    try:
        apply_table(remove=False, dry_run=dry_run)
        if not args.start_from_current:
            execute_point("clearance_high", 10.0, execute=execute, dry_run=dry_run)
        gripper(0.017, 3.0, 3.0, 15, dry_run=dry_run, stop_on_stall=False)
        execute_point("pregrasp_high", 8.0, execute=execute, dry_run=dry_run)
        execute_point("pregrasp", 8.0, execute=execute, dry_run=dry_run)
        gripper(args.close_position, args.close_effort, 3.0, 12, dry_run=dry_run, stop_on_stall=True)
        apply_table(remove=True, dry_run=dry_run)
        table_removed = True
        execute_point("lift", 8.0, execute=execute, dry_run=dry_run)
        apply_table(remove=False, dry_run=dry_run)
        table_removed = False
    except subprocess.CalledProcessError as exc:
        print(f"Sequence stopped: command failed with return code {exc.returncode}", file=sys.stderr)
        return int(exc.returncode)
    finally:
        if table_removed and not dry_run:
            try:
                apply_table(remove=False, dry_run=False)
            except subprocess.CalledProcessError:
                print("WARNING: failed to restore front_table after failure.", file=sys.stderr)

    print("\nTemplate grasp sequence complete.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
