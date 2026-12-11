"""RabbitMQ consumer for batch anomaly detection events.

Input message schema is a DetectionRequest JSON object. Invalid messages are dead-lettered;
transient processing failures receive up to three delayed retries.
"""
import json
import os

import pika
from pydantic import ValidationError

from .api import get_detector, get_publisher, get_store
from .schemas import DetectionRequest

MAX_RETRIES = 3
RETRY_DELAY_MS = 5000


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


def _declare_queues(channel, queue: str) -> tuple[str, str]:
    retry_queue = f"{queue}.retry"
    dead_queue = f"{queue}.dead"
    channel.queue_declare(
        queue=queue,
        durable=True,
        arguments={"x-dead-letter-exchange": "", "x-dead-letter-routing-key": dead_queue},
    )
    channel.queue_declare(queue=dead_queue, durable=True)
    channel.queue_declare(
        queue=retry_queue,
        durable=True,
        arguments={
            "x-message-ttl": RETRY_DELAY_MS,
            "x-dead-letter-exchange": "",
            "x-dead-letter-routing-key": queue,
        },
    )
    return retry_queue, dead_queue


def run() -> None:
    url = os.getenv("RABBITMQ_URL")
    queue = os.getenv("RABBITMQ_INPUT_QUEUE")
    if not url or not queue:
        raise RuntimeError("RABBITMQ_URL and RABBITMQ_INPUT_QUEUE must be configured")
    connection = pika.BlockingConnection(pika.URLParameters(url))
    channel = connection.channel()
    retry_queue, _ = _declare_queues(channel, queue)
    channel.basic_qos(prefetch_count=1)

    def callback(ch, method, properties, body):
        try:
            process_message(body)
        except (json.JSONDecodeError, ValidationError, ValueError):
            ch.basic_nack(delivery_tag=method.delivery_tag, requeue=False)
        except Exception:
            headers = dict((properties.headers or {}) if properties else {})
            retry_count = int(headers.get("x-fixforward-retry-count", 0))
            if retry_count >= MAX_RETRIES:
                ch.basic_nack(delivery_tag=method.delivery_tag, requeue=False)
            else:
                headers["x-fixforward-retry-count"] = retry_count + 1
                retry_properties = pika.BasicProperties(
                    content_type=getattr(properties, "content_type", None),
                    content_encoding=getattr(properties, "content_encoding", None),
                    headers=headers,
                    delivery_mode=2,
                    correlation_id=getattr(properties, "correlation_id", None),
                    message_id=getattr(properties, "message_id", None),
                    type=getattr(properties, "type", None),
                )
                ch.basic_publish(
                    exchange="",
                    routing_key=retry_queue,
                    body=body,
                    properties=retry_properties,
                    mandatory=True,
                )
                ch.basic_ack(delivery_tag=method.delivery_tag)
        else:
            ch.basic_ack(delivery_tag=method.delivery_tag)

    channel.basic_consume(queue=queue, on_message_callback=callback, auto_ack=False)
    try:
        channel.start_consuming()
    finally:
        connection.close()


if __name__ == "__main__":
    run()
