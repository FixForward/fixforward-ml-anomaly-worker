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
