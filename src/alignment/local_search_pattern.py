from __future__ import annotations


DEFAULT_SEARCH_PATTERN_M = [
    [0.0, 0.0],
    [0.0005, 0.0],
    [-0.0005, 0.0],
    [0.0, 0.0005],
    [0.0, -0.0005],
    [0.0005, 0.0005],
    [0.0005, -0.0005],
    [-0.0005, 0.0005],
    [-0.0005, -0.0005],
]


def local_search_pattern(step_m: float = 0.0005) -> list[list[float]]:
    scale = float(step_m) / 0.0005
    return [[float(x) * scale, float(y) * scale] for x, y in DEFAULT_SEARCH_PATTERN_M]
