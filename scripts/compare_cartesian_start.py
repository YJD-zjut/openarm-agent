"""Compare two recorded Cartesian starts before grouping repeat trials."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np
import yaml

from j4_terminal_test import position_codes


def read_start(directory):
    with (directory / "motion.csv").open() as stream:
        first = next(csv.DictReader(stream))
    config = yaml.safe_load((directory / "bound.yaml").read_text())
    params = config["cartesian_position_outer_loop"]["ros__parameters"]
    result = {
        name: np.array([float(first[f"{name}{joint}"]) for joint in range(1, 8)])
        for name in ("q_actual", "correction", "dq_filtered")
    }
    result["wire_codes"] = position_codes(params["expected_retained_reference"])
    return result


def compare(baseline, candidate):
    a, b = read_start(baseline), read_start(candidate)
    limits = {"q_actual": .003, "correction": .002, "dq_filtered": .01}
    differences = {key: float(np.max(abs(a[key] - b[key]))) for key in limits}
    code_difference = int(np.max(abs(a["wire_codes"] - b["wire_codes"])))
    return {
        "screening_limits_rad_or_rad_s": limits,
        "max_differences": differences,
        "max_wire_code_difference": code_difference,
        "matched": code_difference == 0 and all(differences[k] <= v for k, v in limits.items()),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(args.baseline, args.candidate), indent=2))
