from fixforward_ml.messaging import RabbitMQPublisher


def test_publisher_is_disabled_without_url(monkeypatch):
    monkeypatch.delenv("RABBITMQ_URL", raising=False)
    publisher = RabbitMQPublisher()
    assert publisher.enabled is False
    # No broker is required for the local/unit test path.
    assert publisher.publish is not None
