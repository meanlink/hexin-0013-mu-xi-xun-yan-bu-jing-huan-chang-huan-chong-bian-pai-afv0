import math

import numpy as np

from domain.trial_estimates import MIN_SIGNATURE_SAMPLES, estimate_signature

MOVE = {
    "panels": 5, "crew": 4, "crossing_m": 12, "hold_seconds": 6,
}


def _samples(n, elapsed_fn):
    rows = []
    rng = np.random.default_rng(7)
    for i in range(n):
        rows.append({
            **MOVE,
            "sample_code": f"S-{i:03d}",
            "elapsed_seconds": int(elapsed_fn(i, rng)),
        })
    return rows


def test_unestimable_when_too_few_same_workload_samples():
    history = _samples(MIN_SIGNATURE_SAMPLES - 1, lambda i, rng: 40 + rng.integers(-3, 4))
    # Add plenty of samples for *other* workloads: they must not count.
    history += [
        {"panels": 9, "crew": 2, "crossing_m": 30, "hold_seconds": 0,
         "sample_code": "X", "elapsed_seconds": 80}
        for _ in range(50)
    ]
    result = estimate_signature(MOVE, history)
    assert result["p50_seconds"] is None
    assert result["p90_seconds"] is None
    assert "same-workload" in result["estimate_reason"]


def test_estimable_quantiles_floor_and_ordering():
    history = _samples(40, lambda i, rng: 50 + rng.integers(-6, 7))
    result = estimate_signature(MOVE, history)
    assert result["estimate_reason"] is None
    assert result["p50_seconds"] >= MOVE["hold_seconds"] + 1
    assert result["p90_seconds"] >= result["p50_seconds"]


def test_quantiles_track_a_slower_workload():
    fast = _samples(30, lambda i, rng: 35 + rng.integers(-2, 3))
    slow_history = [
        {**MOVE, "panels": 10, "crew": 2, "crossing_m": 30, "hold_seconds": 0,
         "sample_code": f"F-{i}", "elapsed_seconds": v}
        for i, v in enumerate(range(60, 90))
    ]
    slow_move = {"panels": 10, "crew": 2, "crossing_m": 30, "hold_seconds": 0}
    fast_result = estimate_signature(MOVE, fast)
    slow_result = estimate_signature(slow_move, slow_history)
    assert slow_result["p90_seconds"] > fast_result["p90_seconds"]
    # P90-P50 spread is the ranking key used by the trial list.
    assert isinstance(slow_result["p90_seconds"] - slow_result["p50_seconds"], int)
    assert math.isfinite(slow_result["p90_seconds"])
