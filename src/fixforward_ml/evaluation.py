"""Reproducible evaluation for a preselected, labelled holdout cohort.

The detector is unsupervised and computes cohort-relative scores. This command
therefore evaluates a complete, independently selected cohort; it does not
train on one split and score another. Never describe synthetic fixture results
as production model evidence.
"""
import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd
from sklearn.metrics import confusion_matrix

from .detector import AnomalyDetector, evaluate_predictions
from .schemas import AnomalyRecord

LABEL_COLUMN = "is_anomaly"


def evaluate_csv(dataset_path: str | Path, contamination_values: list[float]) -> dict:
    path = Path(dataset_path)
    raw = path.read_bytes()
    frame = pd.read_csv(path)
    if LABEL_COLUMN not in frame.columns:
        raise ValueError(f"Dataset must contain the {LABEL_COLUMN!r} ground-truth column")
    labels_series = frame.pop(LABEL_COLUMN)
    numeric_labels = pd.to_numeric(labels_series, errors="coerce")
    if numeric_labels.isna().any() or not numeric_labels.isin([0, 1]).all():
        raise ValueError("Ground-truth labels must be non-null integers: 0=normal, 1=anomaly")
    labels = numeric_labels.astype(int).tolist()
    if len(set(labels)) != 2:
        raise ValueError("Evaluation cohort must contain both normal and anomaly examples")
    records = [AnomalyRecord(**row) for row in frame.to_dict(orient="records")]
    reports = []
    for contamination in contamination_values:
        results = AnomalyDetector().detect(records, contamination=contamination)
        predictions = [int(result.is_anomaly) for result in results]
        metrics = evaluate_predictions(labels, predictions)
        tn, fp, fn, tp = confusion_matrix(labels, predictions, labels=[0, 1]).ravel().tolist()
        false_positive_ids = [records[i].record_id for i, (actual, predicted) in enumerate(zip(labels, predictions)) if actual == 0 and predicted == 1]
        false_negative_ids = [records[i].record_id for i, (actual, predicted) in enumerate(zip(labels, predictions)) if actual == 1 and predicted == 0]
        reports.append({
            "contamination": contamination,
            **metrics,
            "confusion_matrix": {"true_negative": tn, "false_positive": fp, "false_negative": fn, "true_positive": tp},
            "false_positive_rate": fp / (fp + tn) if fp + tn else 0.0,
            "false_negative_rate": fn / (fn + tp) if fn + tp else 0.0,
            "false_positive_record_ids": false_positive_ids,
            "false_negative_record_ids": false_negative_ids,
        })
    return {
        "dataset": path.name,
        "dataset_sha256": hashlib.sha256(raw).hexdigest(),
        "records": len(records),
        "label_counts": {"normal": labels.count(0), "anomaly": labels.count(1)},
        "evaluation_method": "unsupervised cohort-relative evaluation on a preselected labelled holdout cohort; labels are used only for metrics",
        "synthetic_data_warning": "Metrics from synthetic fixtures are regression checks, not production performance evidence.",
        "reports": reports,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate anomaly detection on a preselected labelled holdout CSV")
    parser.add_argument("csv", help="CSV containing source features and is_anomaly labels (0=normal, 1=anomaly)")
    parser.add_argument("--contamination", default="0.03,0.05,0.08,0.10,0.15",
                        help="Comma-separated contamination values to compare")
    parser.add_argument("--output", help="Optional path for a JSON evaluation report")
    args = parser.parse_args()
    values = [float(value.strip()) for value in args.contamination.split(",") if value.strip()]
    if not values or any(value <= 0 or value > 0.25 for value in values):
        parser.error("contamination values must be in (0, 0.25]")
    report = evaluate_csv(args.csv, values)
    rendered = json.dumps(report, indent=2)
    if args.output:
        Path(args.output).write_text(rendered + "\n", encoding="utf-8")
    print(rendered)


if __name__ == "__main__":
    main()
