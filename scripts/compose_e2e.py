from __future__ import annotations

import json
import os
import time
import urllib.request

import pika


API_BASE = os.getenv("ANOMALY_API_BASE_URL", "http://127.0.0.1:8088")
RABBITMQ_URL = os.getenv(
    "COMPOSE_RABBITMQ_URL",
    "amqp://fixforward-ci:fixforward-ci-password@127.0.0.1:5673/%2F",
)


def request_json(path: str, *, method: str = "GET", payload: dict | None = None):
    body = None if payload is None else json.dumps(payload).encode()
    request = urllib.request.Request(
        f"{API_BASE}{path}",
        data=body,
        headers={"Content-Type": "application/json"} if body is not None else {},
        method=method,
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        return json.load(response)


def wait_for_api() -> None:
    last_error = None
    for _ in range(60):
        try:
            request_json("/health")
            return
        except Exception as exc:  # startup is expected to be transient
            last_error = exc
            time.sleep(2)
    raise AssertionError(f"Anomaly API did not become healthy: {last_error}")


def make_cohort(prefix: str) -> list[dict]:
    records = [
        {
            "record_id": f"{prefix}-{index}",
            "entity_type": "repair_job",
            "repair_cost": 100 + index,
            "job_duration_hours": 2 + index / 10,
            "repeated_repairs_30d": 0,
            "daily_job_count": 20,
        }
        for index in range(12)
    ]
    records.append(
        {
            "record_id": f"{prefix}-outlier",
            "entity_type": "repair_job",
            "repair_cost": 9800,
            "job_duration_hours": 75,
            "repeated_repairs_30d": 15,
            "daily_job_count": 400,
        }
    )
    return records


def main() -> None:
    wait_for_api()

    api_result = request_json(
        "/v1/anomalies/detect",
        method="POST",
        payload={"records": make_cohort("compose-api")},
    )
    assert api_result["records_processed"] == 13
    assert any(
        item["record_id"] == "compose-api-outlier" and item["is_anomaly"]
        for item in api_result["results"]
    ), "HTTP detection did not flag the synthetic outlier"

    parameters = pika.URLParameters(RABBITMQ_URL)
    connection = pika.BlockingConnection(parameters)
    channel = connection.channel()

    # The consumer declares the input queue and its retry/dead-letter topology.
    input_records = make_cohort("compose-queue")
    channel.basic_publish(
        exchange="",
        routing_key="fixforward.ml.anomaly.input",
        body=json.dumps({"records": input_records}).encode(),
        properties=pika.BasicProperties(
            content_type="application/json",
            delivery_mode=2,
        ),
    )

    persisted = False
    for _ in range(60):
        stored = request_json("/v1/anomalies?limit=1000")
        if any(
            item["record_id"] == "compose-queue-outlier" and item["is_anomaly"]
            for item in stored
        ):
            persisted = True
            break
        time.sleep(2)
    assert persisted, "RabbitMQ input was not consumed and persisted"

    event = None
    for _ in range(30):
        method, properties, body = channel.basic_get(
            queue="fixforward.ml.anomaly.detected",
            auto_ack=True,
        )
        if method is not None:
            envelope = json.loads(body)
            if envelope.get("data", {}).get("record_id") == "compose-queue-outlier":
                event = envelope
                break
        time.sleep(1)

    connection.close()
    assert event is not None, "No anomaly output event was published"
    assert event["event_type"] == "ml.anomaly.detected.v1"
    print("Compose E2E passed: HTTP detection, RabbitMQ consumption, persistence and output event")


if __name__ == "__main__":
    main()
