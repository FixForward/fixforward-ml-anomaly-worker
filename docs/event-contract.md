# Anomaly Worker Event Contract (Prototype)

This document records the standalone prototype contract. It is not yet an approved cross-service FixForward event contract.

## Input

The optional consumer listens on the durable queue configured by `RABBITMQ_INPUT_QUEUE` (Compose default: `fixforward.ml.anomaly.input`). Producers publish a JSON `DetectionRequest` to that queue using the default exchange, with the queue name as routing key.

```json
{
  "records": [
    {
      "record_id": "repair-123",
      "entity_type": "repair_job",
      "occurred_at": "2026-12-11T10:00:00Z",
      "repair_cost": 9500,
      "job_duration_hours": 48,
      "repeated_repairs_30d": 5,
      "daily_job_count": 120
    }
  ],
  "contamination": 0.08
}
```

A batch must contain one entity type. Each record must provide at least one feature.

## Output

- Exchange: `fixforward.events` (topic, durable).
- Routing key: `ml.anomaly.detected.v1`.
- Event type: `ml.anomaly.detected.v1`.
- Schema version: `1`.
- Durable output queue: `fixforward.ml.anomaly.detected` (prototype sink queue, bound to the output routing key).
- Delivery: persistent JSON message with publisher confirms and mandatory routing.
- Event ID/message ID: deterministic anomaly result ID for a given entity type, record ID, occurrence timestamp and model.

```json
{
  "event_id": "deterministic-id",
  "event_type": "ml.anomaly.detected.v1",
  "schema_version": 1,
  "occurred_at": "2026-12-11T10:00:00Z",
  "data": {
    "anomaly_id": "deterministic-id",
    "record_id": "repair-123",
    "entity_type": "repair_job",
    "is_anomaly": true,
    "anomaly_score": 0.97,
    "model": "robust-zscore+isolation-forest",
    "reasons": ["repair_cost is unusually far from this batch baseline"],
    "feature_values": {"repair_cost": 9500}
  }
}
```

## Retry behavior

Malformed messages are rejected without requeue and dead-lettered to `<input-queue>.dead`. Transient processing failures are sent to `<input-queue>.retry`, delayed for five seconds and retried up to three times. Exhausted messages are dead-lettered. Input consumer acknowledges only after persistence and output publishing have succeeded.

## Approval required before cross-service production use

The owning teams must approve producer service, queue/exchange topology, canonical field names/units, identity/privacy constraints, event schema and versioning, downstream consumer, idempotency/retention requirements and production database ownership. Do not send customer-identifying data in this event unless explicitly approved.
