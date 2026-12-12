# R8 Production Readiness — Proposal, Not an Approved Contract

This document separates engineering controls already implemented in the worker from decisions that must be approved by the owning FixForward teams. Nothing here grants production approval or changes ownership of shared infrastructure.

## 1. Current prototype contract

The worker accepts a DetectionRequest containing a homogeneous batch of records. Supported entity types are repair_job, provider and operations.

| Field | Current meaning | Current validation |
|---|---|---|
| record_id | Source record identifier | Required, 1–128 characters |
| entity_type | Cohort/entity category | Required enum |
| occurred_at | Source event time | ISO datetime; naive values are interpreted as UTC |
| repair_cost | Repair cost numeric value | Optional, finite, non-negative |
| job_duration_hours | Duration in hours | Optional, finite, non-negative |
| repeated_repairs_30d | Repeat count over 30 days | Optional, non-negative integer |
| daily_job_count | Daily operational volume | Optional, non-negative integer |

A record must contain at least one feature. A request must contain 1–5000 records and one entity type.

### Unresolved canonical semantics

- repair_cost currently has no currency code. Do not compare costs across currencies. The upstream owner must confirm the currency field, ISO 4217 code, conversion policy (if any), and effective timestamp before production.
- occurred_at is normalized to an aware timestamp, but the producer must confirm whether it represents job creation, completion, invoice, or another event.
- job_duration_hours means elapsed hours in the prototype. The producer must confirm start/end timestamps, pause handling, and timezone source.
- repeated_repairs_30d means a count over the preceding 30 calendar days in the prototype. The producer must confirm window boundaries and the entity/product linkage.
- daily_job_count is a count, but the producer must define the business day, timezone, and cohort scope.
- Missing feature values are median-imputed within the submitted batch; all-missing columns become zero. Production owners must explicitly approve this behavior or choose rejection/feature-specific handling.

## 2. Proposed event envelope

The prototype output event is:
- event_type: ml.anomaly.detected.v1
- schema_version: 1
- topic exchange: fixforward.events
- routing key: ml.anomaly.detected.v1
- event ID: deterministic anomaly result ID
- payload: anomaly ID, source record ID, entity type, source occurrence time, flag, relative score, model name, reasons, and feature values.

The current input queue default is fixforward.ml.anomaly.input. The current output sink queue default is fixforward.ml.anomaly.detected.

These names are implementation defaults only. Platform and service owners must approve the producer, exchange, routing key, queue ownership, durability, permissions, consumer group, schema registry/versioning policy, replay behavior and compatibility guarantees.

## 3. Delivery, retries and idempotency

The worker declares a durable input queue, retry queue and dead-letter queue. Transient failures use a configurable delay (RABBITMQ_RETRY_DELAY_MS, default 5000 ms) and retry limit (RABBITMQ_MAX_RETRIES, default 3). Invalid payloads are dead-lettered. The original delivery is acknowledged only after retry publication succeeds.

Result IDs are deterministic for a source entity type, record ID, occurrence timestamp and model name. Persistence ignores duplicate result IDs rather than replacing the original record. Output consumers must deduplicate by event_id; publisher confirms do not create end-to-end exactly-once delivery.

The platform owner must approve retry count/delay, DLQ ownership and alerting, message TTL, replay/redrive procedure, maximum payload size, publisher permissions and consumer idempotency behavior.

## 4. Authentication and data protection

Protected HTTP endpoints can enforce a bearer token. Set ANOMALY_AUTH_REQUIRED=true in shared environments; if the flag is true and ANOMALY_API_TOKEN is absent, the API fails closed with HTTP 503. The default remains false for isolated local development and tests.

Before production, replace or front the shared static token with the platform-approved service identity mechanism, scope/rotate credentials, restrict network access, avoid logging source payloads, and define data minimization, encryption, access audit and retention/deletion rules.

## 5. Persistence

SQLite is a standalone prototype adapter only. The platform/data owner must nominate the production database and owning service, schema/migrations, backup/recovery objectives, retention/deletion policy, access controls, encryption, audit requirements and operational support owner.

## 6. Model validation protocol

The checked-in labelled CSV is synthetic and must never be represented as production model evidence.

For representative historical data:
1. Obtain data provenance, lawful/approved purpose, label definitions and label adjudication process.
2. Remove direct identifiers and minimize fields before transfer.
3. Define the unit of observation, cohort segmentation, time window and label maturity period.
4. Use a chronological or otherwise leakage-safe holdout selected before tuning.
5. Report precision, recall, F1, confusion matrix, false-positive count/rate and false-negative count/rate, overall and for approved relevant cohorts.
6. Review false positives/negatives with domain experts; select thresholds against investigation capacity and documented harm.
7. Record dataset version/hash, split method, code commit, model version, parameters and evaluation report.
8. Monitor drift, missingness, alert volume and subgroup differences after deployment.

No production acceptance threshold is assumed here. The model score is relative to a submitted batch and is not a calibrated probability. All results remain advisory; human review is required before any customer/provider-impacting action.

## 7. Required approvals to close Issue #3

| Decision/evidence | Required owner | Evidence to attach |
|---|---|---|
| Upstream producer and source event | Owning service team | Named service, event owner and approved schema |
| Canonical field units/semantics | Domain + producer team | Signed field dictionary and validation rules |
| Exchange, routing, queues, retry/DLQ | Platform/messaging team | Approved topology, ACLs, retry and redrive runbook |
| Production persistence and retention | Platform/data owner | Database owner, migration, retention and access policy |
| Labelled historical dataset | Data/domain owner | Provenance, label definitions, approved de-identified dataset |
| Out-of-sample metrics and thresholds | ML + domain reviewers | Reproducible report and documented acceptance thresholds |
| Downstream consumer | Consuming service owner | Consumer contract, idempotency and end-to-end acceptance |

Until all rows have evidence, R8 may be described as implementation/CI complete but not production integrated or production accepted.
