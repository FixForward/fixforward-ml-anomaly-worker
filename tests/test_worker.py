import json
from unittest.mock import MagicMock

import pytest

from fixforward_ml import worker


def test_process_message_persists_and_publishes(monkeypatch):
    detector = MagicMock()
    results = [MagicMock(is_anomaly=True), MagicMock(is_anomaly=False)]
    detector.detect.return_value = results
    store = MagicMock()
    publisher = MagicMock()
    monkeypatch.setattr(worker, "get_detector", lambda: detector)
    monkeypatch.setattr(worker, "get_store", lambda: store)
    monkeypatch.setattr(worker, "get_publisher", lambda: publisher)
    payload = {"records": [{"record_id": "r1", "entity_type": "repair_job", "repair_cost": 100}]}
    assert worker.process_message(json.dumps(payload).encode()) == 2
    store.save_many.assert_called_once_with(results)
    publisher.publish.assert_called_once_with(results[0])


def test_process_message_rejects_invalid_payload():
    with pytest.raises(Exception):
        worker.process_message(b'{"records":[]}')
