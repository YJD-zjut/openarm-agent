#!/usr/bin/env python3
"""Import a Label Studio YOLO export into this project's dataset layout.

Label Studio's YOLO export currently:
- prefixes each label filename with a hash segment
- may use a class ordering that differs from this project's data.yaml

This script normalizes filenames, remaps class ids to the project's class ids,
and writes the resulting YOLO txt labels into the requested output directory.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import zipfile
from pathlib import Path

import yaml


HASHED_NAME_RE = re.compile(r"^[0-9a-f]+-(.*)\.txt$")


def load_target_classes(data_yaml: Path) -> dict[str, int]:
    with data_yaml.open("r", encoding="utf-8") as f:
        raw = yaml.safe_load(f)
    names = raw.get("names", {})
    if not isinstance(names, dict):
        raise ValueError(f"Unexpected names section in {data_yaml}")
    return {str(name): int(idx) for idx, name in names.items()}


def load_source_classes(zf: zipfile.ZipFile) -> dict[int, str]:
    if "notes.json" in zf.namelist():
        notes = json.loads(zf.read("notes.json").decode("utf-8"))
        categories = notes.get("categories", [])
        if categories:
            return {int(item["id"]): str(item["name"]) for item in categories}
    if "classes.txt" in zf.namelist():
        classes = [
            line.strip()
            for line in zf.read("classes.txt").decode("utf-8").splitlines()
            if line.strip()
        ]
        return {idx: name for idx, name in enumerate(classes)}
    raise ValueError("Could not find source class metadata in zip export.")


def normalize_label_name(label_name: str) -> str:
    base = os.path.basename(label_name)
    match = HASHED_NAME_RE.match(base)
    if match:
        return match.group(1) + ".txt"
    return base


def remap_label_text(text: str, source_classes: dict[int, str], target_classes: dict[str, int]) -> str:
    output_lines: list[str] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) != 5:
            raise ValueError(f"Unexpected YOLO line: {raw_line!r}")
        source_id = int(parts[0])
        if source_id not in source_classes:
            raise KeyError(f"Source class id {source_id} missing from export metadata")
        class_name = source_classes[source_id]
        if class_name not in target_classes:
            raise KeyError(f"Class name {class_name!r} not found in target data.yaml")
        target_id = target_classes[class_name]
        output_lines.append(" ".join([str(target_id), *parts[1:]]))
    return "\n".join(output_lines) + ("\n" if output_lines else "")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--zip", required=True, help="Path to Label Studio YOLO export zip")
    parser.add_argument("--output-dir", required=True, help="Target labels directory")
    parser.add_argument("--data-yaml", required=True, help="Project YOLO data.yaml")
    parser.add_argument("--image-dir", help="Optional image directory for coverage reporting")
    args = parser.parse_args()

    zip_path = Path(args.zip).expanduser().resolve()
    output_dir = Path(args.output_dir).expanduser().resolve()
    data_yaml = Path(args.data_yaml).expanduser().resolve()
    image_dir = Path(args.image_dir).expanduser().resolve() if args.image_dir else None

    output_dir.mkdir(parents=True, exist_ok=True)

    target_classes = load_target_classes(data_yaml)
    with zipfile.ZipFile(zip_path) as zf:
        source_classes = load_source_classes(zf)
        label_paths = sorted(
            name for name in zf.namelist() if name.startswith("labels/") and name.endswith(".txt")
        )
        imported = 0
        normalized_bases: set[str] = set()
        for label_path in label_paths:
            normalized_name = normalize_label_name(label_path)
            normalized_bases.add(normalized_name)
            content = zf.read(label_path).decode("utf-8")
            remapped = remap_label_text(content, source_classes, target_classes)
            (output_dir / normalized_name).write_text(remapped, encoding="utf-8")
            imported += 1

    print(f"Imported {imported} label files into {output_dir}")
    print(f"Source classes: {source_classes}")
    print(f"Target classes: {target_classes}")

    if image_dir and image_dir.exists():
        image_names = {
            p.name
            for p in image_dir.iterdir()
            if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png"}
        }
        labeled_images = {Path(name).with_suffix(".jpg").name for name in normalized_bases}
        matched = image_names & labeled_images
        missing = sorted(image_names - labeled_images)
        extra = sorted(labeled_images - image_names)
        print(f"Image coverage: matched={len(matched)} missing={len(missing)} extra={len(extra)}")
        if missing:
            print("Missing labels for images:")
            for item in missing[:20]:
                print(f"  - {item}")
        if extra:
            print("Labels without matching images:")
            for item in extra[:20]:
                print(f"  - {item}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
