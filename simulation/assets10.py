"""Procedural tabletop surrogates. Simulator input only, full dimensions in metres."""
from xml.etree import ElementTree as ET
import numpy as np


def add(body, shape, size, color, i, mass):
    x, y, z = size
    parts = []
    if shape == "fruit":
        parts = [dict(type="ellipsoid", size=(x, y, z))]
    elif shape == "arc":
        for j in range(7):
            a, b = (j - 3.5) / 3.5, (j - 2.5) / 3.5

            def point(t):
                return [(x - z) * t, y * (2 * t * t - 1), 0]

            parts.append(
                dict(
                    type="capsule",
                    size=[z * (1 - 0.035 * abs(j - 3))],
                    fromto=point(a) + point(b),
                )
            )
    elif shape == "flask":
        parts = [
            dict(type="cylinder", size=[x, 0.8 * z], pos=[0, 0, -0.2 * z]),
            dict(type="cylinder", size=[0.52 * x, 0.2 * z], pos=[0, 0, 0.8 * z]),
        ]
    else:
        raise ValueError("unknown simulation asset")
    for j, part in enumerate(parts):
        ET.SubElement(
            body,
            "geom",
            name=f"block{i}__{j}",
            rgba=color,
            friction="1 .005 .0001",
            mass=str(mass / len(parts)),
            **{
                k: v if isinstance(v, str) else " ".join(map(str, v))
                for k, v in part.items()
            },
        )
