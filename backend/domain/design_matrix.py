import hashlib
import json

import numpy as np

from core.errors import DomainError

RAW_FIELDS = ("panels", "crew", "crossing_m", "hold_seconds")
FEATURE_NAMES = ("panels", "crew", "crossing_m", "hold_seconds", "panels_per_crew")


def design_matrix(rows):
    return np.array([
        [*(row[field] for field in RAW_FIELDS), row["panels"] / row["crew"]]
        for row in rows
    ], dtype=float)


def split_history(rows):
    days = sorted({row["measured_on"] for row in rows})
    if len(rows) < 30 or len(days) < 5:
        raise DomainError(409, "at least 30 timings over five rehearsal days are required")
    cutoff = days[-max(1, len(days) // 5)]
    training = [row for row in rows if row["measured_on"] < cutoff]
    validation = [row for row in rows if row["measured_on"] >= cutoff]
    if len(training) < 24 or len(validation) < 6:
        raise DomainError(409, "timing coverage is too uneven for chronological validation")
    return training, validation


def out_of_range_cues(cues, samples):
    ranges = {
        field: (min(row[field] for row in samples), max(row[field] for row in samples))
        for field in RAW_FIELDS
    }
    return [
        cue["cue_code"] for cue in cues
        if any(not low <= cue[field] <= high for field, (low, high) in ranges.items())
    ]


def training_digest(rows):
    payload = json.dumps(rows, sort_keys=True, ensure_ascii=False, default=str).encode()
    return hashlib.sha256(payload).hexdigest()
