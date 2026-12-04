#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_LOG_DIR = REPO_ROOT / "logs" / "pointcloud_guided_grasp"
DEFAULT_OUTPUT_DIR = REPO_ROOT / "results" / "pointcloud_guided_grasp"


CSV_FIELDS = [
    "trial_id",
    "started_at",
    "block",
    "script_status",
    "operator_result",
    "effective_result",
    "failure_reason",
    "note",
    "xy_shift_cm",
    "shift_x_cm",
    "shift_y_cm",
    "shift_z_cm",
    "center_x_m",
    "center_y_m",
    "center_z_m",
    "max_xy_shift_cm",
    "max_template_delta_deg",
    "last_phase",
    "error_type",
    "error_message",
    "log_path",
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Summarize pointcloud-guided grasp trial logs into CSV and Markdown. "
            "This is the bridge from real-robot trials to paper tables and skill-graph metrics."
        )
    )
    parser.add_argument("--log-dir", type=Path, default=DEFAULT_LOG_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--date", help="Only include trial IDs starting with YYYYMMDD, e.g. 20260714.")
    parser.add_argument("--out-prefix", default=None)
    return parser.parse_args()


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def last_phase(phases: list[dict[str, Any]]) -> str:
    if not phases:
        return ""
    phase = phases[-1]
    name = phase.get("name", "")
    status = phase.get("status", "")
    return f"{name}:{status}" if status else name


def classify_effective_result(payload: dict[str, Any]) -> tuple[str, str, str]:
    label = payload.get("operator_label") or {}
    script_status = str(payload.get("status", "unknown"))
    if label:
        result = str(label.get("result") or ("success" if label.get("success") else "failure"))
        reason = str(label.get("reason", ""))
        return result, result, reason

    if script_status == "success":
        return "", "unlabeled_script_success", ""
    if script_status == "failed":
        error = payload.get("error") or {}
        return "", "script_failure", str(error.get("type", ""))
    return "", script_status or "unknown", ""


def flatten_trial(path: Path, payload: dict[str, Any]) -> dict[str, Any]:
    detection = payload.get("initial_detection") or {}
    args = payload.get("args") or {}
    error = payload.get("error") or {}
    center = detection.get("center_xyz") or [None, None, None]
    shift = detection.get("template_shift_cm") or [None, None, None]
    operator_result, effective_result, reason = classify_effective_result(payload)

    return {
        "trial_id": payload.get("trial_id", path.stem),
        "started_at": payload.get("started_at", ""),
        "block": detection.get("block") or args.get("block", ""),
        "script_status": payload.get("status", ""),
        "operator_result": operator_result,
        "effective_result": effective_result,
        "failure_reason": reason,
        "note": payload.get("note", ""),
        "xy_shift_cm": detection.get("xy_shift_cm", ""),
        "shift_x_cm": shift[0],
        "shift_y_cm": shift[1],
        "shift_z_cm": shift[2],
        "center_x_m": center[0],
        "center_y_m": center[1],
        "center_z_m": center[2],
        "max_xy_shift_cm": detection.get("max_xy_shift_cm", ""),
        "max_template_delta_deg": args.get("max_template_delta_deg", ""),
        "last_phase": last_phase(payload.get("phases") or []),
        "error_type": error.get("type", ""),
        "error_message": error.get("message", ""),
        "log_path": str(path.relative_to(REPO_ROOT)),
    }


def result_bucket(row: dict[str, Any]) -> str:
    value = str(row["effective_result"])
    if value == "success":
        return "success"
    if value in {"failure", "script_failure"}:
        return "failure"
    return value


def write_csv(rows: list[dict[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def write_markdown(rows: list[dict[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    total = len(rows)
    counts = Counter(result_bucket(row) for row in rows)
    labeled = [row for row in rows if row["operator_result"]]
    labeled_counts = Counter(result_bucket(row) for row in labeled)

    bands: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        xy = row.get("xy_shift_cm")
        if xy == "" or xy is None:
            bands["unknown"].append(row)
            continue
        xy_float = float(xy)
        if xy_float <= 3.0:
            bands["0-3cm"].append(row)
        elif xy_float <= 7.0:
            bands["3-7cm"].append(row)
        elif xy_float <= 9.0:
            bands["7-9cm"].append(row)
        else:
            bands[">9cm"].append(row)

    lines = [
        "# Pointcloud Guided Grasp Trial Summary",
        "",
        f"- Generated at: `{datetime.now().isoformat(timespec='seconds')}`",
        f"- Total trials: `{total}`",
        f"- Labeled trials: `{len(labeled)}`",
        f"- Result counts: `{dict(counts)}`",
        f"- Labeled result counts: `{dict(labeled_counts)}`",
        "",
        "## Shift Bands",
        "",
        "| Band | Trials | Success | Failure | Other |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for band in ["0-3cm", "3-7cm", "7-9cm", ">9cm", "unknown"]:
        items = bands.get(band, [])
        band_counts = Counter(result_bucket(row) for row in items)
        success = band_counts.get("success", 0)
        failure = band_counts.get("failure", 0)
        other = len(items) - success - failure
        lines.append(f"| {band} | {len(items)} | {success} | {failure} | {other} |")

    lines.extend(
        [
            "",
            "## Trials",
            "",
            "| Trial | Result | XY cm | Last Phase | Reason |",
            "| --- | --- | ---: | --- | --- |",
        ]
    )
    for row in rows:
        xy = row["xy_shift_cm"]
        xy_text = "" if xy == "" else f"{float(xy):.2f}"
        reason = str(row["failure_reason"] or row["error_type"] or "")
        lines.append(
            f"| `{row['trial_id']}` | {row['effective_result']} | {xy_text} | "
            f"{row['last_phase']} | {reason} |"
        )

    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    args = parse_args()
    candidates = sorted(args.log_dir.glob("*_red_block.json"))
    if args.date:
        candidates = [path for path in candidates if path.name.startswith(args.date)]
    rows = [flatten_trial(path, read_json(path)) for path in candidates]

    prefix = args.out_prefix or (f"{args.date}_" if args.date else "") + "pointcloud_grasp_trials"
    csv_path = args.output_dir / f"{prefix}.csv"
    md_path = args.output_dir / f"{prefix}.md"
    write_csv(rows, csv_path)
    write_markdown(rows, md_path)
    print(f"wrote {csv_path}")
    print(f"wrote {md_path}")
    print(f"trials={len(rows)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
