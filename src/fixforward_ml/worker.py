"""Optional RabbitMQ input consumer for batch anomaly detection events."""
import json
import os

import pika
from pydantic import ValidationError

from .api import get_detector, get_publisher, get_store
from .schemas import DetectionRequest


def process_message(body: bytes) -> int:
    payload = json.loads(body)
    request = DetectionRequest.model_validate(payload)
    results = get_detector().detect(request.records, request.contamination)
    get_store().save_many(results)
    publisher = get_publisher()
    for result in results:
        if result.is_anomaly:
            publisher.publish(result)
    return len(results)


def run() -> None:
    url = os.getenv("RABBITMQ_URL")
    queue = os.getenv("RABBITMQ_INPUT_QUEUE")
    if not url or not queue:
        raise RuntimeError("RABBITMQ_URL and RABBITMQ_INPUT_QUEUE must be configured")
    connection = pika.BlockingConnection(pika.URLParameters(url))
    channel = connection.channel()
    channel.queue_declare(queue=queue, durable=True)
    channel.basic_qos(prefetch_count=1)

    def callback(ch, method, properties, body):
        try:
            process_message(body)
        except (json.JSONDecodeError, ValidationError, ValueError):
            ch.basic_nack(delivery_tag=method.delivery_tag, requeue=False)
        except Exception:
            ch.basic_nack(delivery_tag=method.delivery_tag, requeue=True)
        else:
            ch.basic_ack(delivery_tag=method.delivery_tag)

    channel.basic_consume(queue=queue, on_message_callback=callback, auto_ack=False)
    try:
        channel.start_consuming()
    finally:
        connection.close()


if __name__ == "__main__":
    run()
