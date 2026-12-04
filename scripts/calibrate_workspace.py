#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path
import sys

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    calibration_path = REPO_ROOT / "config" / "calibration.yaml"
    payload = yaml.safe_load(calibration_path.read_text(encoding="utf-8"))
    payload["homography"]["enabled"] = True
    calibration_path.write_text(yaml.safe_dump(payload, allow_unicode=True, sort_keys=False), encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
