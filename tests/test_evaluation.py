from pathlib import Path

import pandas as pd
import pytest

from fixforward_ml.evaluation import evaluate_csv


def test_evaluation_report_contains_metrics_and_dataset_fingerprint(tmp_path):
    rows = []
    for index in range(20):
        anomaly = index in {18, 19}
        rows.append({
            "record_id": f"job-{index}",
            "entity_type": "repair_job",
            "repair_cost": 9000 if anomaly else 100 + index,
            "job_duration_hours": 60 if anomaly else 2 + index / 10,
            "repeated_repairs_30d": 10 if anomaly else 0,
            "daily_job_count": 300 if anomaly else 20,
            "is_anomaly": int(anomaly),
        })
    path = tmp_path / "holdout.csv"
    pd.DataFrame(rows).to_csv(path, index=False)
    report = evaluate_csv(path, [0.08])
    assert len(report["dataset_sha256"]) == 64
    assert report["records"] == 20
    assert report["label_counts"] == {"normal": 18, "anomaly": 2}
    assert report["reports"][0]["confusion_matrix"]["true_positive"] >= 1
    assert "synthetic" in report["synthetic_data_warning"].lower()


def test_evaluation_rejects_single_class_dataset(tmp_path):
    path = tmp_path / "bad.csv"
    pd.DataFrame([{
        "record_id": "a", "entity_type": "repair_job",
        "repair_cost": 10, "is_anomaly": 0,
    }]).to_csv(path, index=False)
    with pytest.raises(ValueError, match="both normal and anomaly"):
        evaluate_csv(path, [0.08])
