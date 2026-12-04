#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]


def add_point(points: list[tuple[float, float, float, int, int, int]], x: float, y: float, z: float, rgb: tuple[int, int, int]) -> None:
    points.append((float(x), float(y), float(z), int(rgb[0]), int(rgb[1]), int(rgb[2])))


def sample_square_face(
    points: list[tuple[float, float, float, int, int, int]],
    *,
    axis: str,
    sign: int,
    half: float,
    step: float,
    color: tuple[int, int, int],
    circular_hole_radius: float | None = None,
    cross_recess: bool = False,
) -> None:
    coords = [(-half + i * step) for i in range(int(round((2 * half) / step)) + 1)]
    for a in coords:
        for b in coords:
            radius = math.hypot(a, b)
            if circular_hole_radius is not None and radius < circular_hole_radius:
                continue
            recess = 0.0
            if cross_recess and (abs(a) < 0.0012 or abs(b) < 0.0012) and max(abs(a), abs(b)) < 0.0075:
                recess = 0.0015
            value = sign * half
            if axis == "x":
                x, y, z = value - sign * recess, a, b
            elif axis == "y":
                x, y, z = a, value - sign * recess, b
            else:
                x, y, z = a, b, value - sign * recess
            add_point(points, x, y, z, color)


def sample_cylinder_side(
    points: list[tuple[float, float, float, int, int, int]],
    *,
    radius: float,
    z_min: float,
    z_max: float,
    radial_steps: int,
    height_steps: int,
    color: tuple[int, int, int],
) -> None:
    for i in range(radial_steps):
        theta = 2.0 * math.pi * i / radial_steps
        x = radius * math.cos(theta)
        y = radius * math.sin(theta)
        for j in range(height_steps + 1):
            z = z_min + (z_max - z_min) * j / height_steps
            add_point(points, x, y, z, color)


def sample_disk(
    points: list[tuple[float, float, float, int, int, int]],
    *,
    radius_inner: float,
    radius_outer: float,
    z: float,
    radial_steps: int,
    ring_steps: int,
    color: tuple[int, int, int],
) -> None:
    for i in range(radial_steps):
        theta = 2.0 * math.pi * i / radial_steps
        for j in range(ring_steps + 1):
            r = radius_inner + (radius_outer - radius_inner) * j / max(1, ring_steps)
            add_point(points, r * math.cos(theta), r * math.sin(theta), z, color)


def sample_hole_feature(
    points: list[tuple[float, float, float, int, int, int]],
    *,
    face: str,
    half: float,
    radius: float,
    depth: float,
    radial_steps: int,
    depth_steps: int,
    color: tuple[int, int, int],
) -> None:
    # Adds cylindrical inner-wall points just inside a hole. It is an approximation for registration,
    # not a watertight manufacturing mesh.
    axis = face[-1]
    sign = 1 if face[0] == "+" else -1
    for i in range(radial_steps):
        theta = 2.0 * math.pi * i / radial_steps
        a = radius * math.cos(theta)
        b = radius * math.sin(theta)
        for j in range(depth_steps + 1):
            inset = depth * j / depth_steps
            value = sign * (half - inset)
            if axis == "x":
                x, y, z = value, a, b
            elif axis == "y":
                x, y, z = a, value, b
            else:
                x, y, z = a, b, value
            add_point(points, x, y, z, color)


def write_ply(path: Path, points: list[tuple[float, float, float, int, int, int]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        f.write("ply\n")
        f.write("format ascii 1.0\n")
        f.write(f"element vertex {len(points)}\n")
        f.write("property float x\n")
        f.write("property float y\n")
        f.write("property float z\n")
        f.write("property uchar red\n")
        f.write("property uchar green\n")
        f.write("property uchar blue\n")
        f.write("end_header\n")
        for x, y, z, r, g, b in points:
            f.write(f"{x:.7f} {y:.7f} {z:.7f} {r} {g} {b}\n")


def add_vertex(vertices: list[tuple[float, float, float]], x: float, y: float, z: float) -> int:
    vertices.append((float(x), float(y), float(z)))
    return len(vertices)


def add_quad(
    vertices: list[tuple[float, float, float]],
    faces: list[tuple[int, int, int]],
    p00: tuple[float, float, float],
    p10: tuple[float, float, float],
    p11: tuple[float, float, float],
    p01: tuple[float, float, float],
) -> None:
    i00 = add_vertex(vertices, *p00)
    i10 = add_vertex(vertices, *p10)
    i11 = add_vertex(vertices, *p11)
    i01 = add_vertex(vertices, *p01)
    faces.append((i00, i10, i11))
    faces.append((i00, i11, i01))


def face_point(axis: str, sign: int, value: float, a: float, b: float) -> tuple[float, float, float]:
    if axis == "x":
        return value, a, b
    if axis == "y":
        return a, value, b
    return a, b, value


def add_square_face_mesh(
    vertices: list[tuple[float, float, float]],
    faces: list[tuple[int, int, int]],
    *,
    axis: str,
    sign: int,
    half: float,
    step: float,
    circular_hole_radius: float | None = None,
) -> None:
    n = int(round((2 * half) / step))
    coords = [(-half + i * (2 * half / n)) for i in range(n + 1)]
    value = sign * half
    for i in range(n):
        for j in range(n):
            a0, a1 = coords[i], coords[i + 1]
            b0, b1 = coords[j], coords[j + 1]
            center_radius = math.hypot((a0 + a1) * 0.5, (b0 + b1) * 0.5)
            if circular_hole_radius is not None and center_radius < circular_hole_radius:
                continue
            p00 = face_point(axis, sign, value, a0, b0)
            p10 = face_point(axis, sign, value, a1, b0)
            p11 = face_point(axis, sign, value, a1, b1)
            p01 = face_point(axis, sign, value, a0, b1)
            if sign < 0:
                add_quad(vertices, faces, p00, p01, p11, p10)
            else:
                add_quad(vertices, faces, p00, p10, p11, p01)


def add_z_cylinder_mesh(
    vertices: list[tuple[float, float, float]],
    faces: list[tuple[int, int, int]],
    *,
    radius: float,
    z_min: float,
    z_max: float,
    radial_steps: int,
    cap_top: bool,
) -> None:
    bottom = []
    top = []
    for i in range(radial_steps):
        theta = 2.0 * math.pi * i / radial_steps
        x = radius * math.cos(theta)
        y = radius * math.sin(theta)
        bottom.append(add_vertex(vertices, x, y, z_min))
        top.append(add_vertex(vertices, x, y, z_max))
    for i in range(radial_steps):
        j = (i + 1) % radial_steps
        faces.append((bottom[i], bottom[j], top[j]))
        faces.append((bottom[i], top[j], top[i]))
    if cap_top:
        center = add_vertex(vertices, 0.0, 0.0, z_max)
        for i in range(radial_steps):
            j = (i + 1) % radial_steps
            faces.append((center, top[i], top[j]))


def add_hole_wall_mesh(
    vertices: list[tuple[float, float, float]],
    faces: list[tuple[int, int, int]],
    *,
    face: str,
    half: float,
    radius: float,
    depth: float,
    radial_steps: int,
) -> None:
    axis = face[-1]
    sign = 1 if face[0] == "+" else -1
    outer_ring = []
    inner_ring = []
    for i in range(radial_steps):
        theta = 2.0 * math.pi * i / radial_steps
        a = radius * math.cos(theta)
        b = radius * math.sin(theta)
        outer_ring.append(add_vertex(vertices, *face_point(axis, sign, sign * half, a, b)))
        inner_ring.append(add_vertex(vertices, *face_point(axis, sign, sign * (half - depth), a, b)))
    for i in range(radial_steps):
        j = (i + 1) % radial_steps
        if sign > 0:
            faces.append((outer_ring[i], outer_ring[j], inner_ring[j]))
            faces.append((outer_ring[i], inner_ring[j], inner_ring[i]))
        else:
            faces.append((outer_ring[i], inner_ring[j], outer_ring[j]))
            faces.append((outer_ring[i], inner_ring[i], inner_ring[j]))


def generate_mesh(args: argparse.Namespace) -> tuple[list[tuple[float, float, float]], list[tuple[int, int, int]]]:
    size = float(args.size_mm) / 1000.0
    half = size * 0.5
    peg_radius = float(args.peg_diameter_mm) / 2000.0
    peg_height = float(args.peg_height_mm) / 1000.0
    hole_radius = float(args.hole_diameter_mm) / 2000.0
    hole_depth = float(args.hole_depth_mm) / 1000.0
    step = float(args.surface_step_mm) / 1000.0
    vertices: list[tuple[float, float, float]] = []
    faces: list[tuple[int, int, int]] = []

    add_square_face_mesh(vertices, faces, axis="z", sign=1, half=half, step=step)
    add_square_face_mesh(vertices, faces, axis="z", sign=-1, half=half, step=step, circular_hole_radius=hole_radius)
    add_square_face_mesh(vertices, faces, axis="x", sign=1, half=half, step=step, circular_hole_radius=hole_radius)
    add_square_face_mesh(vertices, faces, axis="x", sign=-1, half=half, step=step, circular_hole_radius=hole_radius)
    add_square_face_mesh(vertices, faces, axis="y", sign=1, half=half, step=step, circular_hole_radius=hole_radius)
    add_square_face_mesh(vertices, faces, axis="y", sign=-1, half=half, step=step, circular_hole_radius=hole_radius)
    add_z_cylinder_mesh(vertices, faces, radius=peg_radius, z_min=half, z_max=half + peg_height, radial_steps=96, cap_top=True)
    for face in ["-z", "+x", "-x", "+y", "-y"]:
        add_hole_wall_mesh(vertices, faces, face=face, half=half, radius=hole_radius, depth=hole_depth, radial_steps=96)
    return vertices, faces


def write_obj(path: Path, vertices: list[tuple[float, float, float]], faces: list[tuple[int, int, int]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        f.write("# Simplified 20mm connector block mesh for CAD-based pose estimation\n")
        f.write("o lego_like_20mm_block\n")
        for x, y, z in vertices:
            f.write(f"v {x:.7f} {y:.7f} {z:.7f}\n")
        for i, j, k in faces:
            f.write(f"f {i} {j} {k}\n")


def generate(args: argparse.Namespace) -> tuple[list[tuple[float, float, float, int, int, int]], dict]:
    size = float(args.size_mm) / 1000.0
    half = size * 0.5
    peg_radius = float(args.peg_diameter_mm) / 2000.0
    peg_height = float(args.peg_height_mm) / 1000.0
    hole_radius = float(args.hole_diameter_mm) / 2000.0
    hole_depth = float(args.hole_depth_mm) / 1000.0
    step = float(args.surface_step_mm) / 1000.0
    red = (220, 30, 30)
    dark_red = (120, 10, 10)
    points: list[tuple[float, float, float, int, int, int]] = []

    sample_square_face(points, axis="z", sign=1, half=half, step=step, color=red, circular_hole_radius=None)
    sample_square_face(points, axis="z", sign=-1, half=half, step=step, color=red, circular_hole_radius=hole_radius, cross_recess=True)
    sample_square_face(points, axis="x", sign=1, half=half, step=step, color=red, circular_hole_radius=hole_radius)
    sample_square_face(points, axis="x", sign=-1, half=half, step=step, color=red, circular_hole_radius=hole_radius)
    sample_square_face(points, axis="y", sign=1, half=half, step=step, color=red, circular_hole_radius=hole_radius)
    sample_square_face(points, axis="y", sign=-1, half=half, step=step, color=red, circular_hole_radius=hole_radius)

    sample_cylinder_side(
        points,
        radius=peg_radius,
        z_min=half,
        z_max=half + peg_height,
        radial_steps=96,
        height_steps=10,
        color=red,
    )
    sample_disk(
        points,
        radius_inner=0.0,
        radius_outer=peg_radius,
        z=half + peg_height,
        radial_steps=96,
        ring_steps=8,
        color=red,
    )
    for face in ["-z", "+x", "-x", "+y", "-y"]:
        sample_hole_feature(
            points,
            face=face,
            half=half,
            radius=hole_radius,
            depth=hole_depth,
            radial_steps=96,
            depth_steps=8,
            color=dark_red,
        )

    metadata = {
        "name": "lego_like_20mm_block",
        "unit": "meter",
        "assumptions": [
            "Approximate CAD for perception/registration, not a manufacturing-accurate mesh.",
            "Block body is modeled as a 20 mm cube.",
            "Peg face is +Z. Peg is modeled as a 7 mm diameter, 4 mm high cylinder.",
            "Other five faces have approximate 7 mm circular holes.",
            "The -Z face includes an approximate cross recess.",
        ],
        "size_xyz_m": [size, size, size],
        "connectors": {
            "peg_top": {
                "type": "peg",
                "face": "+z",
                "position_m": [0.0, 0.0, half + peg_height * 0.5],
                "tip_position_m": [0.0, 0.0, half + peg_height],
                "axis": [0.0, 0.0, 1.0],
                "diameter_m": peg_radius * 2.0,
                "height_m": peg_height,
            },
            "holes": [
                {
                    "type": "hole",
                    "face": face,
                    "diameter_m": hole_radius * 2.0,
                    "approximate_depth_m": hole_depth,
                }
                for face in ["-z", "+x", "-x", "+y", "-y"]
            ],
        },
        "num_points": len(points),
    }
    return points, metadata


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate simplified CAD point cloud for the 20mm connector block.")
    parser.add_argument("--output-ply", type=Path, default=REPO_ROOT / "assets" / "cad" / "lego_like_20mm_block_points.ply")
    parser.add_argument("--output-obj", type=Path, default=REPO_ROOT / "assets" / "cad" / "lego_like_20mm_block_mesh.obj")
    parser.add_argument("--metadata-json", type=Path, default=REPO_ROOT / "assets" / "cad" / "lego_like_20mm_block_metadata.json")
    parser.add_argument("--size-mm", type=float, default=20.0)
    parser.add_argument("--peg-diameter-mm", type=float, default=7.0)
    parser.add_argument("--peg-height-mm", type=float, default=4.0)
    parser.add_argument("--hole-diameter-mm", type=float, default=7.0)
    parser.add_argument("--hole-depth-mm", type=float, default=2.0)
    parser.add_argument("--surface-step-mm", type=float, default=0.75)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    points, metadata = generate(args)
    vertices, faces = generate_mesh(args)
    write_ply(args.output_ply, points)
    write_obj(args.output_obj, vertices, faces)
    metadata["mesh_obj"] = str(args.output_obj.relative_to(REPO_ROOT))
    metadata["num_mesh_vertices"] = len(vertices)
    metadata["num_mesh_faces"] = len(faces)
    args.metadata_json.parent.mkdir(parents=True, exist_ok=True)
    args.metadata_json.write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"points: {len(points)}")
    print(f"mesh_vertices: {len(vertices)}")
    print(f"mesh_faces: {len(faces)}")
    print(f"saved_ply: {args.output_ply}")
    print(f"saved_obj: {args.output_obj}")
    print(f"saved_metadata: {args.metadata_json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
