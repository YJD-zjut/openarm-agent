"""Replay laptop recordings through the offline EASG policy."""
import argparse
import hashlib
import json
import math
import shutil
import subprocess
import time
from dataclasses import asdict
from pathlib import Path
from statistics import median

from .easg_action_policy import (ENDPOINT, OPTIONS, EASGActionPolicy, finite,
                                 observation_errors, rigid_transform)


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


def overlay(raw, projection):
    """Render a same-frame, already calibrated projection from the laptop."""
    image_size = subprocess.run(
        ["identify", "-format", "%w %h", "jpeg:-"], input=raw, capture_output=True, check=True,
    ).stdout.split()
    width, height = map(int, image_size)
    points = [projection[key] for key in ("origin", "x", "y", "z")]
    if any(not isinstance(p, list) or len(p) != 2 or not all(finite(v) for v in p)
           or not (1 <= p[0] < width - 1 and 1 <= p[1] < height - 1) for p in points):
        raise ValueError("axis projection lies outside the image")
    origin = points[0]
    args = ["convert", "jpeg:-"]
    for color, label, end in zip(("red", "lime", "dodgerblue"), "XYZ", points[1:]):
        dx, dy = end[0] - origin[0], end[1] - origin[1]
        length = math.hypot(dx, dy)
        if length < 4:
            raise ValueError("degenerate axis projection")
        ux, uy = dx / length, dy / length
        x, y = end
        ax, ay = x - ux * 7, y - uy * 7
        tail = f"{ax - uy * 3},{ay + ux * 3} {ax + uy * 3},{ay - ux * 3}"
        args += ["-stroke", color, "-strokewidth", "2", "-fill", color, "-draw",
                 f"line {origin[0]},{origin[1]} {x},{y} polygon {x},{y} {tail}",
                 "-font", "DejaVu-Sans", "-pointsize", "12", "-stroke", "none",
                 "-draw", f"text {x + 3},{y} '+{label}'"]
    return subprocess.run(args + ["png:-"], input=raw, capture_output=True, check=True).stdout


def score(row, reference, metadata):
    """Compare with a labeled independent desired endpoint in the robot base frame."""
    if not reference:
        return {"status": "reference_unavailable"}
    geometry = metadata.get("grounding") or {}
    transform = geometry.get("T_base_tcp")
    target = reference.get("target_base_xyz_m")
    if (reference.get("kind") not in ("independent_geometry", "recorded_motion")
            or not reference.get("source")
            or not metadata.get("revision") or reference.get("revision") != metadata["revision"]
            or not geometry.get("base_frame") or reference.get("base_frame") != geometry["base_frame"]
            or not rigid_transform(transform) or not isinstance(target, list) or len(target) != 3
            or not all(finite(v) for v in target)):
        return {"status": "reference_invalid"}
    delta_base_cm = [(value - transform[i][3]) * 100 for i, value in enumerate(target)]
    delta = [sum(transform[i][j] * delta_base_cm[i] for i in range(3)) for j in range(3)]
    distance = math.hypot(*delta)
    result = {"reference_delta_tcp_cm": delta, "reference_distance_cm": distance}
    action = row["predicted_action"]
    if row["action_errors"] or action is None:
        return dict(result, status="prediction_unavailable")
    distance_error = abs(action["distance_cm"] - distance)
    result.update(status="scored", distance_error_cm=distance_error,
                  scale_reasonable=distance_error <= max(0.5, 0.25 * distance),
                  angle_error_deg=None, direction_correct=None)
    if distance > 1e-6:
        if action["distance_cm"] == 0:
            result["direction_correct"] = False
        else:
            direction = action["direction_tcp"]
            cosine = sum(a * b for a, b in zip(direction, delta)) / (math.hypot(*direction) * distance)
            angle = math.degrees(math.acos(max(-1, min(1, cosine))))
            result.update(angle_error_deg=angle, direction_correct=angle <= 30)
    return result


def run_sample(policy, sample, manifest_dir, destination, task, variants):
    destination.mkdir()
    image_path = manifest_dir / sample["image"]
    metadata_path = manifest_dir / sample["metadata"]
    raw = image_path.read_bytes()
    metadata = json.loads(metadata_path.read_text())
    shutil.copyfile(image_path, destination / "raw.jpg")
    shutil.copyfile(metadata_path, destination / "observation.json")
    image_info = metadata.get("image") or {}
    geometry = metadata.get("grounding") or {}
    input_errors = []
    if (image_info.get("encoding") != "jpeg" or image_info.get("camera_id") != "d435"
            or image_info.get("role") != "wrist" or image_info.get("rendered_grounding") is not False
            or not raw.startswith(b"\xff\xd8") or not raw.endswith(b"\xff\xd9")):
        input_errors.append("raw_d435_unavailable")
    capture = image_info.get("received_unix_ns")
    # Frozen observation time isolates modality and model effects in a recorded replay.
    # Acceptance still checks the wall clock inside the policy.
    reference_time = sample.get("evaluation_unix_ns", capture)
    if type(reference_time) is not int or reference_time <= 0:
        reference_time = time.time_ns()
    geometry_errors = observation_errors(metadata, reference_time)
    axes_errors = list(input_errors)
    axes_image = None
    if geometry.get("projection_valid") is not True or geometry_errors:
        axes_errors.append("verified_tcp_projection_unavailable")
    elif not axes_errors:
        try:
            axes_image = overlay(raw, geometry["projection_px"])
            (destination / "tcp.png").write_bytes(axes_image)
        except (KeyError, ValueError, TypeError, OSError, subprocess.CalledProcessError):
            axes_errors.append("tcp_projection_render_failed")
    depth = geometry.get("approach_distance_m")
    depth_cm = (100 * depth if finite(depth) and geometry.get("approach_axis_tcp") == [0, 0, 1]
                and geometry.get("distance_valid") is True and not axes_errors else None)
    rows = []
    history = sample.get("history")
    reference = sample.get("reference")
    for variant in variants:
        payload_image = raw if variant == "A" else axes_image
        errors = input_errors if variant == "A" else axes_errors
        for think in (False, True):
            for use_history in ((False, True) if history else (False,)):
                row = policy.predict(
                    task, payload_image, metadata, variant=variant, think=think,
                    depth_cm=depth_cm if variant == "C" else None,
                    history=history if use_history else None, input_errors=errors,
                )
                row.update(sample=sample["id"], variant=variant, think=think,
                           history_enabled=use_history, recorded_history=history if use_history else None,
                           reference=reference, capture_time_ns=capture, evaluation_time_ns=reference_time,
                           replay_time_observation_errors=geometry_errors,
                           input_image=("raw.jpg" if variant == "A" else "tcp.png") if payload_image else None,
                           input_sha256=hashlib.sha256(payload_image).hexdigest() if payload_image else None,
                           expected_invalid=sample.get("expected_invalid", False))
                row["scores"] = score(row, reference, metadata)
                save(destination / f"{variant}-think{int(think)}-history{int(use_history)}.json", row)
                rows.append(row)
    return rows


def ratio(outcomes):
    return {"passed": sum(outcomes), "total": len(outcomes),
            "rate": sum(outcomes) / len(outcomes) if outcomes else None}


def summarize(rows):
    groups = {}
    for row in rows:
        key = f"{row['variant']}/think={row['think']}/history={row['history_enabled']}"
        groups.setdefault(key, []).append(row)
    report = {}
    for key, group in groups.items():
        output = [r for r in group if r["latency_ms"] is not None]
        invalid = [r for r in group if r["expected_invalid"]]
        report[key] = {
            "samples": len(group), "model_outputs": len(output),
            "thinking_states": {state: sum(r.get("thinking_state") == state for r in output)
                                for state in ("present", "absent", "empty", "unconfirmed")},
            "inference_failed": sum(r["status"] == "inference_failed" for r in group),
            "input_unavailable": sum(r["status"] == "input_unavailable" for r in group),
            "syntax_validity": ratio([r["syntax_valid"] is True for r in output]),
            "action_semantic_validity": ratio([r["action_errors"] == [] for r in output]),
            "validated_action_rate": ratio([r["validated_action"] is not None for r in output]),
            "invalid_observation_rejection": ratio([bool(r["observation_errors"])
                                                    and r["validated_action"] is None for r in invalid]),
            "direction_accuracy": ratio([r["scores"]["direction_correct"] for r in group
                                         if r["scores"].get("direction_correct") is not None]),
            "reasonable_scale": ratio([r["scores"]["scale_reasonable"] for r in group
                                        if r["scores"].get("scale_reasonable") is not None]),
            "median_latency_ms": median(r["latency_ms"] for r in output) if output else None,
        }
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--raw-template", action="store_true")
    parser.add_argument("--format-example", action="store_true",
                        help="add one valid action serialization example to the prompt")
    parser.add_argument("--num-predict", type=int, default=OPTIONS["num_predict"])
    parser.add_argument("--sample")
    parser.add_argument("--variant", choices=["A", "B", "C"])
    args = parser.parse_args()
    if not 0 < args.num_predict <= 3000:
        parser.error("--num-predict must be between 1 and 3000")
    manifest = json.loads(args.manifest.read_text())
    samples = [sample for sample in manifest["samples"]
               if args.sample is None or sample["id"] == args.sample]
    manifest["samples"] = samples
    ids = [sample["id"] for sample in samples]
    if not ids or len(set(ids)) != len(ids) or any(
        name in ("", ".", "..") or Path(name).name != name for name in ids
    ):
        parser.error("sample ids must be unique directory names")
    args.output.mkdir(parents=True)
    save(args.output / "manifest.json", manifest)
    policy = EASGActionPolicy(raw_template=args.raw_template, num_predict=args.num_predict,
                              format_example=args.format_example)
    variants = [args.variant] if args.variant else list("ABC")
    save(args.output / "config.json", {**asdict(policy), "endpoint": ENDPOINT,
                                       "options": {**OPTIONS, "num_predict": policy.num_predict},
                                       "variants": variants})
    rows = []
    for sample in samples:
        rows.extend(run_sample(policy, sample, args.manifest.parent,
                               args.output / sample["id"], manifest["task"], variants))
    save(args.output / "summary.json", {
        "model": policy.model, "groups": summarize(rows),
        "matched_abc_sample_ids": [
            sample["id"] for sample in samples
            if all(any(row["sample"] == sample["id"] and row["variant"] == variant
                       and row["latency_ms"] is not None for row in rows) for variant in "ABC")
        ],
        "predictions": sum(row["predicted_action"] is not None for row in rows),
        "validated_actions": sum(row["validated_action"] is not None for row in rows),
        "executed_actions": 0,
    })


if __name__ == "__main__":
    main()
