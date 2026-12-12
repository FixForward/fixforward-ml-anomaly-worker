from fixforward_ml.persistence import ResultStore
from fixforward_ml.schemas import AnomalyResult
from datetime import datetime, timezone


def test_store_round_trip(tmp_path):
    store = ResultStore(str(tmp_path / "results.db"))
    result = AnomalyResult(
        record_id="r1", entity_type="repair_job", occurred_at=datetime.now(timezone.utc),
        is_anomaly=True, anomaly_score=0.9, model="test", reasons=["high cost"], feature_values={"repair_cost": 9000},
    )
    store.save_many([result])
    assert store.get(result.anomaly_id).record_id == "r1"
    assert len(store.list_recent(anomalies_only=True)) == 1


def test_duplicate_anomaly_id_does_not_replace_first_result(tmp_path):
    store = ResultStore(str(tmp_path / "idempotent.db"))
    first = AnomalyResult(
        anomaly_id="stable-event-id", record_id="r1", entity_type="repair_job",
        occurred_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        is_anomaly=True, anomaly_score=0.9, model="model-v1",
        reasons=["first"], feature_values={"repair_cost": 9000},
    )
    redelivery = first.model_copy(update={"is_anomaly": False, "reasons": ["changed on retry"]})
    store.save_many([first])
    store.save_many([redelivery])
    persisted = store.get("stable-event-id")
    assert persisted.is_anomaly is True
    assert persisted.reasons == ["first"]
