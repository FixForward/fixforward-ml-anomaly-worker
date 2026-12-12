import json
import os

import pika

from .schemas import AnomalyResult

EVENT_TYPE = "ml.anomaly.detected.v1"
SCHEMA_VERSION = 1


class RabbitMQPublisher:
    """Optional publisher using a versioned event envelope and publisher confirms."""

    def __init__(self, url: str | None = None, exchange: str | None = None):
        self.url = url or os.getenv("RABBITMQ_URL")
        self.exchange = exchange or os.getenv("RABBITMQ_EXCHANGE", "fixforward.events")
        self.routing_key = os.getenv("ANOMALY_ROUTING_KEY", EVENT_TYPE)
        self.output_queue = os.getenv("ANOMALY_OUTPUT_QUEUE", "fixforward.ml.anomaly.detected")

    @property
    def enabled(self) -> bool:
        return bool(self.url)

    def publish(self, result: AnomalyResult) -> None:
        if not self.enabled:
            return
        envelope = {
            "event_id": result.anomaly_id,
            "event_type": EVENT_TYPE,
            "schema_version": SCHEMA_VERSION,
            "occurred_at": result.occurred_at.isoformat(),
            "data": result.model_dump(mode="json"),
        }
        connection = pika.BlockingConnection(pika.URLParameters(self.url))
        try:
            channel = connection.channel()
            channel.exchange_declare(exchange=self.exchange, exchange_type="topic", durable=True)
            # A mandatory publish must have a matching route. Provision the
            # durable output queue/binding here so the HTTP API works even when
            # the background input consumer has not started yet.
            channel.queue_declare(queue=self.output_queue, durable=True)
            channel.queue_bind(
                queue=self.output_queue,
                exchange=self.exchange,
                routing_key=self.routing_key,
            )
            channel.confirm_delivery()
            published = channel.basic_publish(
                exchange=self.exchange,
                routing_key=self.routing_key,
                body=json.dumps(envelope, separators=(",", ":")),
                properties=pika.BasicProperties(
                    content_type="application/json",
                    delivery_mode=2,
                    message_id=result.anomaly_id,
                    type=EVENT_TYPE,
                ),
                mandatory=True,
            )
            if published is False:
                raise RuntimeError("RabbitMQ did not confirm anomaly event publication")
        finally:
            connection.close()
