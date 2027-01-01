"""Paired synthetic U and V shapes. Run from backend with python -m scripts.evaluate_chart_pairs."""

import argparse

import numpy as np

from scripts.evaluate_chart_holdout_v3 import source_module
from tests.domain.test_chart_patterns import series


def evaluate(module, *, exponent: int) -> tuple[int, int]:
    """Vary the duration, depth, trough location and noise with a fixed final rim."""
    hits = total = 0
    for length in (48, 80):
        for depth in (20, 35):
            for position in (0.35, 0.5, 0.65):
                x = np.arange(1, length + 1) / length
                legs = np.where(x < position, (position - x) / position, (x - position) / (1 - position))
                base = 100 - depth + depth * legs**exponent
                for scale in (0.04, 0.08, 0.12, 0.16):
                    for seed in range(1000, 1010):
                        noise = np.random.default_rng(seed).normal(0, depth * scale, length)
                        noise[-1] = 0
                        bars = series([*np.linspace(60, 100, 60), *(base + noise)])
                        patterns = module.detect_patterns("TEST", bars)
                        hits += any(pattern.kind.startswith("cup") for pattern in patterns)
                        total += 1
    return hits, total


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--module-source", help="Alternative chart_patterns.py for comparison")
    module = source_module(parser.parse_args().module_source)
    for name, exponent in (("U", 2), ("V", 1)):
        hits, total = evaluate(module, exponent=exponent)
        print(f"{module.ALGORITHM_VERSION} {name} {hits}/{total}")
