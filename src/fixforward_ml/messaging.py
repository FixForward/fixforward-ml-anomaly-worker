import json
import os

from .schemas import AnomalyResult


class RabbitMQPublisher:
    """Optional publisher. No broker connection is attempted unless configured."""
    def __init__(self, url: str | None = None, exchange: str | None = None):
        self.url = url or os.getenv("RABBITMQ_URL")
        self.exchange = exchange or os.getenv("RABBITMQ_EXCHANGE", "fixforward.events")
        self.routing_key = os.getenv("ANOMALY_ROUTING_KEY", "ml.anomaly.detected.v1")

    @property
    def enabled(self) -> bool:
        return bool(self.url)

    def publish(self, result: AnomalyResult) -> None:
        if not self.enabled:
            return
        import pika
        parameters = pika.URLParameters(self.url)
        connection = pika.BlockingConnection(parameters)
        try:
            channel = connection.channel()
            channel.exchange_declare(exchange=self.exchange, exchange_type="topic", durable=True)
            channel.basic_publish(
                exchange=self.exchange,
                routing_key=self.routing_key,
                body=result.model_dump_json(),
                properties=pika.BasicProperties(content_type="application/json", delivery_mode=2),
                mandatory=True,
            )
        finally:
            connection.close()
