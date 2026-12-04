#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_TRIAL_LOG_DIR = REPO_ROOT / "logs" / "pointcloud_guided_grasp"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Label the latest pointcloud-guided grasp trial.")
    result = parser.add_mutually_exclusive_group(required=True)
    result.add_argument("--success", action="store_true")
    result.add_argument("--failure", action="store_true")
    parser.add_argument("--reason", default="")
    parser.add_argument("--log-dir", type=Path, default=DEFAULT_TRIAL_LOG_DIR)
    parser.add_argument("--trial-log", type=Path)
    return parser.parse_args()


def latest_trial(log_dir: Path) -> Path:
    candidates = sorted(log_dir.glob("*_red_block.json"))
    if not candidates:
        raise FileNotFoundError(f"No trial logs found in {log_dir}")
    return candidates[-1]


def main() -> int:
    args = parse_args()
    path = args.trial_log or latest_trial(args.log_dir)
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["operator_label"] = {
        "success": bool(args.success),
        "result": "success" if args.success else "failure",
        "reason": args.reason,
        "labeled_at": datetime.now().isoformat(timespec="seconds"),
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"labeled {path}: {payload['operator_label']['result']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
