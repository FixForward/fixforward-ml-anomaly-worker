from __future__ import annotations

import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import RobustScaler

from .preprocessing import FEATURES, to_feature_frame
from .schemas import AnomalyRecord, AnomalyResult


class AnomalyDetector:
    """Hybrid robust-statistics + Isolation Forest detector.

    It is intentionally unsupervised: flags are triage signals, not decisions.
    """

    model_name = "robust-zscore+isolation-forest"

    def detect(self, records: list[AnomalyRecord], contamination: float = 0.08) -> list[AnomalyResult]:
        if not records:
            return []
        frame = to_feature_frame(records)
        values = frame.to_numpy(dtype=float)
        scaler = RobustScaler()
        scaled = scaler.fit_transform(values)
        # A constant/single-row batch is valid; the model remains deterministic.
        model = IsolationForest(
            n_estimators=150,
            contamination=contamination,
            random_state=42,
        )
        labels = model.fit_predict(scaled) if len(records) >= 3 else np.ones(len(records), dtype=int)
        raw_scores = -model.score_samples(scaled) if len(records) >= 3 else np.zeros(len(records))
        low, high = float(raw_scores.min()), float(raw_scores.max())
        normalized = (raw_scores - low) / (high - low) if high > low else np.zeros(len(records))

        medians = frame.median(axis=0)
        mads = (frame - medians).abs().median(axis=0).replace(0, np.nan)
        robust_z = ((frame - medians).abs() / (1.4826 * mads)).replace([np.inf, -np.inf], np.nan).fillna(0.0)

        results: list[AnomalyResult] = []
        for index, record in enumerate(records):
            reasons: list[str] = []
            for feature in FEATURES:
                z_value = float(robust_z.iloc[index][feature])
                if z_value >= 3.5:
                    reasons.append(f"{feature} is unusually far from this batch baseline (robust z={z_value:.1f})")
            is_anomaly = bool(labels[index] == -1 or reasons)
            score = max(float(normalized[index]), min(1.0, max(
                [float(robust_z.iloc[index][f]) / 8.0 for f in FEATURES] + [0.0]
            )))
            if is_anomaly and not reasons:
                reasons.append("The record has an unusual multivariate feature combination")
            if not reasons:
                reasons.append("No material deviation detected against this batch baseline")
            feature_values = {feature: float(frame.iloc[index][feature]) for feature in FEATURES}
            results.append(AnomalyResult(
                record_id=record.record_id,
                entity_type=record.entity_type,
                occurred_at=record.occurred_at,
                is_anomaly=is_anomaly,
                anomaly_score=round(min(1.0, max(0.0, score)), 4),
                model=self.model_name,
                reasons=reasons,
                feature_values=feature_values,
            ))
        return results


def evaluate_predictions(y_true: list[int], y_pred: list[int]) -> dict[str, float]:
    """Evaluate labelled examples; labels use 1=anomaly and 0=normal."""
    from sklearn.metrics import precision_score, recall_score, f1_score

    if len(y_true) != len(y_pred) or not y_true:
        raise ValueError("y_true and y_pred must be non-empty and have equal lengths")
    return {
        "precision": float(precision_score(y_true, y_pred, zero_division=0)),
        "recall": float(recall_score(y_true, y_pred, zero_division=0)),
        "f1": float(f1_score(y_true, y_pred, zero_division=0)),
    }
