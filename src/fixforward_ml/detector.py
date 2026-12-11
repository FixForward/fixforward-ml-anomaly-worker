from __future__ import annotations

from uuid import NAMESPACE_URL, uuid5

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
        entity_types = {record.entity_type for record in records}
        if len(entity_types) != 1:
            raise ValueError("A detection batch must contain one entity_type cohort")
        frame = to_feature_frame(records)
        values = frame.to_numpy(dtype=float)
        scaled = RobustScaler().fit_transform(values)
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
        mads = (frame - medians).abs().median(axis=0)
        q75, q25 = frame.quantile(0.75), frame.quantile(0.25)
        robust_z = (frame - medians).abs().copy()
        for feature in FEATURES:
            mad = float(mads[feature])
            # For sparse/discrete features MAD can be zero. Fall back to IQR,
            # then a one-unit floor to avoid flagging every small non-zero count.
            scale = 1.4826 * mad if mad > 0 else float((q75[feature] - q25[feature]) / 1.349)
            scale = max(scale, 1.0)
            robust_z[feature] = robust_z[feature] / scale
        robust_z = robust_z.replace([np.inf, -np.inf], np.nan).fillna(0.0)

        results: list[AnomalyResult] = []
        for index, record in enumerate(records):
            reasons: list[str] = []
            for feature in FEATURES:
                z_value = float(robust_z.iloc[index][feature])
                if z_value >= 3.5:
                    reasons.append(f"{feature} is unusually far from this batch baseline (robust z={z_value:.1f})")
            is_anomaly = bool((labels[index] == -1 and normalized[index] >= 0.8) or reasons)
            score = max(float(normalized[index]), min(1.0, max(
                [float(robust_z.iloc[index][f]) / 8.0 for f in FEATURES] + [0.0]
            )))
            if is_anomaly and not reasons:
                reasons.append("The record has an unusual multivariate feature combination")
            if not reasons:
                reasons.append("No material deviation detected against this batch baseline")
            feature_values = {feature: float(frame.iloc[index][feature]) for feature in FEATURES}
            # Stable identifier makes event publication retries idempotent for a given source record.
            anomaly_id = str(uuid5(
                NAMESPACE_URL,
                f"fixforward:{record.entity_type}:{record.record_id}:{record.occurred_at.isoformat()}:{self.model_name}",
            ))
            results.append(AnomalyResult(
                anomaly_id=anomaly_id,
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
    if set(y_true) - {0, 1} or set(y_pred) - {0, 1}:
        raise ValueError("Labels must use 1=anomaly and 0=normal")
    return {
        "precision": float(precision_score(y_true, y_pred, zero_division=0)),
        "recall": float(recall_score(y_true, y_pred, zero_division=0)),
        "f1": float(f1_score(y_true, y_pred, zero_division=0)),
    }
