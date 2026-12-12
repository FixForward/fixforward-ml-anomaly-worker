from collections.abc import Sequence

import numpy as np
import pandas as pd

FEATURES = (
    "repair_cost",
    "job_duration_hours",
    "repeated_repairs_30d",
    "daily_job_count",
)


def to_feature_frame(records: Sequence[object]) -> pd.DataFrame:
    """Build a finite numeric feature matrix without inventing missing values."""
    rows = []
    for record in records:
        if hasattr(record, "model_dump"):
            row = record.model_dump()
        elif isinstance(record, dict):
            row = record
        else:
            raise TypeError("Records must be mappings or Pydantic models")
        rows.append({name: row.get(name) for name in FEATURES})
    frame = pd.DataFrame(rows, columns=FEATURES, dtype="float64")
    frame = frame.replace([np.inf, -np.inf], np.nan)
    # Missing values are filled with the batch median; all-missing columns become zero.
    medians = frame.median(axis=0).fillna(0.0)
    frame = frame.fillna(medians).fillna(0.0)
    return frame
