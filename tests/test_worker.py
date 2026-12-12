import json
from types import SimpleNamespace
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


def test_delivery_acks_successful_message(monkeypatch):
    monkeypatch.setattr(worker, "process_message", lambda body: 1)
    channel = MagicMock()
    method = SimpleNamespace(delivery_tag=17)
    worker.handle_delivery(channel, method, None, b'{}', "retry")
    channel.basic_ack.assert_called_once_with(delivery_tag=17)
    channel.basic_nack.assert_not_called()


def test_delivery_sends_transient_failure_to_retry_queue(monkeypatch):
    monkeypatch.setattr(worker, "process_message", MagicMock(side_effect=RuntimeError("temporary")))
    channel = MagicMock()
    method = SimpleNamespace(delivery_tag=18)
    properties = SimpleNamespace(headers={}, content_type="application/json", content_encoding=None,
                                 correlation_id="corr", message_id="msg", type="input")
    worker.handle_delivery(channel, method, properties, b'{}', "retry")
    assert channel.basic_publish.call_args.kwargs["routing_key"] == "retry"
    assert channel.basic_publish.call_args.kwargs["properties"].headers["x-fixforward-retry-count"] == 1
    channel.basic_ack.assert_called_once_with(delivery_tag=18)


def test_delivery_dead_letters_after_retry_limit(monkeypatch):
    monkeypatch.setattr(worker, "process_message", MagicMock(side_effect=RuntimeError("temporary")))
    channel = MagicMock()
    method = SimpleNamespace(delivery_tag=19)
    properties = SimpleNamespace(headers={"x-fixforward-retry-count": worker.MAX_RETRIES})
    worker.handle_delivery(channel, method, properties, b'{}', "retry")
    channel.basic_nack.assert_called_once_with(delivery_tag=19, requeue=False)
    channel.basic_publish.assert_not_called()


def test_delivery_dead_letters_invalid_message(monkeypatch):
    monkeypatch.setattr(worker, "process_message", MagicMock(side_effect=ValueError("invalid")))
    channel = MagicMock()
    method = SimpleNamespace(delivery_tag=20)
    worker.handle_delivery(channel, method, None, b'{}', "retry")
    channel.basic_nack.assert_called_once_with(delivery_tag=20, requeue=False)


def test_queue_topology_declares_retry_and_dead_letter(monkeypatch):
    channel = MagicMock()
    retry = worker.declare_queues(channel, "input")
    assert retry == "input.retry"
    declared = [call.kwargs for call in channel.queue_declare.call_args_list]
    assert any(item["queue"] == "input.dead" for item in declared)
    retry_args = next(item["arguments"] for item in declared if item["queue"] == "input.retry")
    assert retry_args["x-message-ttl"] == worker.RETRY_DELAY_MS


def test_output_queue_is_bound_to_anomaly_event(monkeypatch):
    channel = MagicMock()
    monkeypatch.setenv("RABBITMQ_EXCHANGE", "fixforward.events")
    monkeypatch.setenv("ANOMALY_ROUTING_KEY", "ml.anomaly.detected.v1")
    monkeypatch.setenv("ANOMALY_OUTPUT_QUEUE", "anomaly-output")
    worker.declare_output_queue(channel)
    channel.queue_bind.assert_called_once_with(
        queue="anomaly-output", exchange="fixforward.events",
        routing_key="ml.anomaly.detected.v1"
    )


def test_retry_delay_is_configurable(monkeypatch):
    monkeypatch.setenv("RABBITMQ_RETRY_DELAY_MS", "12000")
    channel = MagicMock()
    worker.declare_queues(channel, "input")
    retry_args = next(
        call.kwargs["arguments"]
        for call in channel.queue_declare.call_args_list
        if call.kwargs["queue"] == "input.retry"
    )
    assert retry_args["x-message-ttl"] == 12000


def test_retry_publish_failure_does_not_ack_original(monkeypatch):
    monkeypatch.setattr(worker, "process_message", MagicMock(side_effect=RuntimeError("temporary")))
    channel = MagicMock()
    channel.basic_publish.side_effect = RuntimeError("broker unavailable")
    method = SimpleNamespace(delivery_tag=21)
    properties = SimpleNamespace(headers={})
    with pytest.raises(RuntimeError, match="broker unavailable"):
        worker.handle_delivery(channel, method, properties, b"{}", "retry")
    channel.basic_ack.assert_not_called()
