from datetime import datetime, timezone

import pytest

from fixforward_ml.detector import AnomalyDetector, evaluate_predictions
from fixforward_ml.schemas import AnomalyRecord
from fixforward_ml.preprocessing import to_feature_frame


def record(record_id, cost, duration, repeats=0, jobs=20):
    return AnomalyRecord(record_id=record_id, entity_type="repair_job",
        occurred_at=datetime(2026, 1, 1, tzinfo=timezone.utc), repair_cost=cost,
        job_duration_hours=duration, repeated_repairs_30d=repeats, daily_job_count=jobs)


def test_detect_flags_extreme_repair_record():
    records = [record(f"r{i}", 100 + i, 2 + i / 10) for i in range(12)]
    records.append(record("outlier", 9000, 60, 10, 300))
    results = AnomalyDetector().detect(records)
    flagged = [r for r in results if r.is_anomaly]
    assert any(r.record_id == "outlier" for r in flagged)
    assert all(r.reasons for r in results)


def test_detection_is_deterministic_and_ids_are_idempotent():
    records = [record(f"r{i}", 100 + i, 2 + i / 10) for i in range(10)]
    detector = AnomalyDetector()
    first = detector.detect(records)
    second = detector.detect(records)
    assert [r.anomaly_id for r in first] == [r.anomaly_id for r in second]
    assert [r.is_anomaly for r in first] == [r.is_anomaly for r in second]


def test_single_record_is_handled_without_model_failure():
    assert len(AnomalyDetector().detect([record("one", 100, 2)])) == 1


def test_missing_values_are_preprocessed():
    frame = to_feature_frame([{"repair_cost": None, "job_duration_hours": 2}])
    assert frame.notna().all().all()


def test_zero_mad_feature_outlier_is_reported():
    records = [record(f"r{i}", 100, 2) for i in range(10)]
    records.append(record("outlier", 10000, 2))
    result = next(r for r in AnomalyDetector().detect(records) if r.record_id == "outlier")
    assert result.is_anomaly
    assert any("repair_cost" in reason for reason in result.reasons)


def test_empty_detection_is_safe():
    assert AnomalyDetector().detect([]) == []


def test_labelled_evaluation_metrics():
    metrics = evaluate_predictions([0, 0, 1, 1], [0, 1, 1, 1])
    assert metrics["precision"] == pytest.approx(2 / 3)
    assert metrics["recall"] == 1.0
    assert metrics["f1"] == pytest.approx(0.8)


def test_evaluation_rejects_invalid_labels():
    with pytest.raises(ValueError):
        evaluate_predictions([0, 2], [0, 1])


def test_detector_rejects_mixed_cohorts():
    with pytest.raises(ValueError):
        AnomalyDetector().detect([record("a", 100, 2), AnomalyRecord(record_id="b", entity_type="provider", daily_job_count=10)])
