"""How often the choice in `search.decide` is right, with made-up costs whose true difference is known.

    python3 scripts/research/learner.py [SERIES]

A series is up to 400 searches. One in four is held back. The costs vary as much as real ones: log-normal, sigma 1.
"""
from __future__ import annotations

import random
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from frugly import search

EFFECTS = (1.0, 0.85, 1.15, 0.6, 1.6)  # what a search costs with places, against one without


def share_of_moves(effect: float, series: int, seed: int = 7) -> tuple[float, float]:
    """(share that moved to an earlier hint, share that moved to a later one)."""
    chance, moved = random.Random(seed), [0, 0]
    for _ in range(series):
        data = {"limit": 5, "shown": [], "kept": []}
        for _ in range(search.MOST):
            shown = chance.random() >= 0.25
            cost = min(25 * search.STEP_TOKENS, 25_000 * chance.lognormvariate(0, 1) * (effect if shown else 1))
            data["shown" if shown else "kept"].append(cost)
            data = search.decide(data)
            if data["limit"] != 5 or "before" in data:
                break
        moved[0] += data["limit"] < 5
        moved[1] += data["limit"] > 5
    return moved[0] / series, moved[1] / series


if __name__ == "__main__":
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 5000
    with ProcessPoolExecutor(4) as pool:
        moves = pool.map(share_of_moves, EFFECTS, [count] * len(EFFECTS))
        for effect, (earlier, later) in zip(EFFECTS, moves, strict=True):
            print(f"a search with places costs {effect:.0%}: earlier {earlier:.1%}, later {later:.1%}")
