import math

import numpy as np
from sklearn.linear_model import QuantileRegressor
from sklearn.metrics import mean_pinball_loss
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from core.errors import DomainError
from domain.design_matrix import (
    FEATURE_NAMES,
    design_matrix,
    out_of_range_cues,
    split_history,
    training_digest,
)

QUANTILES = (0.5, 0.9)


def fit_intervals(history, cues):
    train, validation = split_history(history)
    outside = out_of_range_cues(cues, train)
    if outside:
        raise DomainError(409, "cue workload outside training range: " + ", ".join(outside))
    x_train = design_matrix(train)
    x_validation = design_matrix(validation)
    x_cues = design_matrix(cues)
    y_train = np.array([row["elapsed_seconds"] for row in train], dtype=float)
    y_validation = np.array([row["elapsed_seconds"] for row in validation], dtype=float)
    forecasts = {}
    diagnostics = {}
    for quantile in QUANTILES:
        model = make_pipeline(
            StandardScaler(),
            QuantileRegressor(quantile=quantile, alpha=0.02, solver="highs"),
        )
        model.fit(x_train, y_train)
        predicted = model.predict(x_validation)
        forecasts[quantile] = model.predict(x_cues)
        diagnostics[f"p{quantile * 100:.0f}"] = {
            "pinball_loss_seconds": round(float(mean_pinball_loss(y_validation, predicted, alpha=quantile)), 3),
            "empirical_coverage": round(float(np.mean(y_validation <= predicted)), 3),
        }

    estimates = []
    for cue, median, high in zip(cues, forecasts[0.5], forecasts[0.9], strict=True):
        p50 = max(cue["hold_seconds"] + 1, math.ceil(median))
        p90 = max(p50, math.ceil(high))
        estimates.append({**cue, "p50_seconds": p50, "p90_seconds": p90})
    return estimates, {
        "algorithm": "linear_quantile_regression",
        "features": FEATURE_NAMES,
        "training_days": len({row["measured_on"] for row in train}),
        "training_rows": len(train),
        "validation_rows": len(validation),
        "validation_first_day": str(min(row["measured_on"] for row in validation)),
        "validation": diagnostics,
    }, training_digest(history)
