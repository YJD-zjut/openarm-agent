"""Frozen session order. Every call starts a fresh model history and physics scene."""
from research import *

MATRIX = [
    ("F2", "transfer", 801, 12),
    ("F1", "transfer", 801, 12),
    ("E0", "heldout", 811, 10),
    ("E2", "heldout", 811, 10),
    ("E2", "heldout", 812, 10),
    ("E0", "heldout", 812, 10),
    ("E0", "difficult", 813, 10),
    ("E2", "difficult", 813, 10),
    ("E2", "heldout", 814, 10),
    ("E0", "heldout", 814, 10),
    ("E0", "difficult", 815, 10),
    ("E2", "difficult", 815, 10),
    ("P4", "heldout", 816, 12),
]
if __name__ == "__main__":
    for g, scene, seed, budget in MATRIX:
        run(f"{g}:{scene}:{seed}:{budget}", experiment=Trial(g, scene, seed, budget))
