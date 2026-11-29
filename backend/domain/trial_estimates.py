import math

import numpy as np
from sklearn.linear_model import QuantileRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

QUANTILES = (0.5, 0.9)
MIN_SIGNATURE_SAMPLES = 6


def _features(row):
    return [row["panels"], row["crew"], row["crossing_m"], row["hold_seconds"],
            row["panels"] / row["crew"]]


def estimate_signature(move, history):
    """Fit P50/P90 for one move from same-workload samples of the venue class.

    A move whose workload has not been timed often enough cannot be estimated;
    the reason is returned instead of quantiles so it can lead the trial list.
    """
    matching = [
        row for row in history
        if (row["panels"], row["crew"], row["crossing_m"], row["hold_seconds"])
        == (move["panels"], move["crew"], move["crossing_m"], move["hold_seconds"])
    ]
    if len(matching) < MIN_SIGNATURE_SAMPLES:
        return {
            "p50_seconds": None,
            "p90_seconds": None,
            "estimate_reason": (
                f"only {len(matching)} same-workload timings; "
                f"{MIN_SIGNATURE_SAMPLES} required"
            ),
        }

    x_train = np.array([_features(row) for row in matching], dtype=float)
    target = np.array([row["elapsed_seconds"] for row in matching], dtype=float)
    x_move = np.array([_features(move)], dtype=float)
    quantiles = {}
    for quantile in QUANTILES:
        model = make_pipeline(
            StandardScaler(),
            QuantileRegressor(quantile=quantile, alpha=0.02, solver="highs"),
        )
        model.fit(x_train, target)
        quantiles[quantile] = float(model.predict(x_move)[0])

    p50 = max(move["hold_seconds"] + 1, math.ceil(quantiles[0.5]))
    p90 = max(p50, math.ceil(quantiles[0.9]))
    return {
        "p50_seconds": p50,
        "p90_seconds": p90,
        "estimate_reason": None,
    }
