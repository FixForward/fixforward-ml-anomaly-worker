import json
from unittest.mock import MagicMock, patch
from datetime import datetime, timezone

from fixforward_ml.messaging import EVENT_TYPE, RabbitMQPublisher
from fixforward_ml.schemas import AnomalyResult


def sample_result():
    return AnomalyResult(record_id="r1", entity_type="repair_job",
        occurred_at=datetime(2026, 1, 1, tzinfo=timezone.utc), is_anomaly=True,
        anomaly_score=.9, model="test", reasons=["high cost"], feature_values={"repair_cost": 9000})


def test_publisher_is_disabled_without_url(monkeypatch):
    monkeypatch.delenv("RABBITMQ_URL", raising=False)
    publisher = RabbitMQPublisher()
    assert publisher.enabled is False
    publisher.publish(sample_result())


@patch("fixforward_ml.messaging.pika.BlockingConnection")
def test_publisher_declares_exchange_queue_binding_and_confirms_delivery(mock_connection):
    channel = MagicMock()
    connection = MagicMock()
    connection.channel.return_value = channel
    mock_connection.return_value = connection
    RabbitMQPublisher("amqp://user:pass@localhost:5672/%2F").publish(sample_result())
    channel.exchange_declare.assert_called_once()
    channel.queue_declare.assert_called_once_with(queue="fixforward.ml.anomaly.detected", durable=True)
    channel.queue_bind.assert_called_once_with(
        queue="fixforward.ml.anomaly.detected",
        exchange="fixforward.events",
        routing_key=EVENT_TYPE,
    )
    channel.confirm_delivery.assert_called_once()
    channel.basic_publish.assert_called_once()
    call = channel.basic_publish.call_args.kwargs
    assert call["mandatory"] is True
    event = json.loads(call["body"])
    assert event["event_type"] == EVENT_TYPE
    assert event["schema_version"] == 1
    assert event["data"]["record_id"] == "r1"
    connection.close.assert_called_once()
