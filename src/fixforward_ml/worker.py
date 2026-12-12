"""RabbitMQ consumer for batch anomaly detection events.

Input messages contain a DetectionRequest JSON object. Invalid messages are dead-lettered;
transient failures receive a configurable number of delayed retries.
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


def declare_queues(channel, queue: str) -> str:
    retry_queue = f"{queue}.retry"
    dead_queue = f"{queue}.dead"
    retry_delay_ms = int(os.getenv("RABBITMQ_RETRY_DELAY_MS", str(RETRY_DELAY_MS)))
    if retry_delay_ms < 1:
        raise ValueError("RABBITMQ_RETRY_DELAY_MS must be positive")
    channel.queue_declare(
        queue=queue, durable=True,
        arguments={"x-dead-letter-exchange": "", "x-dead-letter-routing-key": dead_queue},
    )
    channel.queue_declare(queue=dead_queue, durable=True)
    channel.queue_declare(
        queue=retry_queue, durable=True,
        arguments={
            "x-message-ttl": retry_delay_ms,
            "x-dead-letter-exchange": "",
            "x-dead-letter-routing-key": queue,
        },
    )
    return retry_queue


def handle_delivery(channel, method, properties, body: bytes, retry_queue: str) -> None:
    try:
        process_message(body)
    except (json.JSONDecodeError, ValidationError, ValueError):
        channel.basic_nack(delivery_tag=method.delivery_tag, requeue=False)
    except Exception:
        headers = dict((properties.headers or {}) if properties else {})
        retry_count = int(headers.get("x-fixforward-retry-count", 0))
        max_retries = int(os.getenv("RABBITMQ_MAX_RETRIES", str(MAX_RETRIES)))
        if max_retries < 0:
            raise ValueError("RABBITMQ_MAX_RETRIES cannot be negative")
        if retry_count >= max_retries:
            channel.basic_nack(delivery_tag=method.delivery_tag, requeue=False)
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
            # Only acknowledge after the retry publish succeeds. A broker error
            # escapes so the unacknowledged original can be redelivered.
            channel.basic_publish(
                exchange="", routing_key=retry_queue, body=body,
                properties=retry_properties, mandatory=True,
            )
            channel.basic_ack(delivery_tag=method.delivery_tag)
    else:
        channel.basic_ack(delivery_tag=method.delivery_tag)


def declare_output_queue(channel) -> None:
    exchange = os.getenv("RABBITMQ_EXCHANGE", "fixforward.events")
    routing_key = os.getenv("ANOMALY_ROUTING_KEY", "ml.anomaly.detected.v1")
    output_queue = os.getenv("ANOMALY_OUTPUT_QUEUE", "fixforward.ml.anomaly.detected")
    channel.exchange_declare(exchange=exchange, exchange_type="topic", durable=True)
    channel.queue_declare(queue=output_queue, durable=True)
    channel.queue_bind(queue=output_queue, exchange=exchange, routing_key=routing_key)


def run() -> None:
    url = os.getenv("RABBITMQ_URL")
    queue = os.getenv("RABBITMQ_INPUT_QUEUE")
    if not url or not queue:
        raise RuntimeError("RABBITMQ_URL and RABBITMQ_INPUT_QUEUE must be configured")
    connection = pika.BlockingConnection(pika.URLParameters(url))
    channel = connection.channel()
    retry_queue = declare_queues(channel, queue)
    declare_output_queue(channel)
    channel.confirm_delivery()
    channel.basic_qos(prefetch_count=1)
    channel.basic_consume(
        queue=queue,
        on_message_callback=lambda ch, method, properties, body:
            handle_delivery(ch, method, properties, body, retry_queue),
        auto_ack=False,
    )
    try:
        channel.start_consuming()
    finally:
        connection.close()


if __name__ == "__main__":
    run()
