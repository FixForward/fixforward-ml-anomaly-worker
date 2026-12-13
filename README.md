# FixForward ML Anomaly Worker

Python/scikit-learn worker for detecting unusual patterns in repair and operational data.

## Scope

- Repair cost and job-duration outliers.
- Repeated repair patterns and operational volume deviations.
- Robust-statistics baseline combined with Isolation Forest.
- Explainable reasons, persisted results, HTTP API and optional RabbitMQ event publishing.

Anomaly results are investigation signals only. They are not proof of fraud, misconduct, poor performance, or grounds for automatic adverse action.

## Run locally

Requires Python 3.11+.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[test]"
uvicorn fixforward_ml.api:app --reload --port 8080
```

Windows PowerShell activation: `.venv\Scripts\Activate.ps1`.

## API

- `GET /health`
- `POST /v1/anomalies/detect`
- `GET /v1/anomalies?limit=100&anomalies_only=false`
- `GET /v1/anomalies/{anomaly_id}`

Example request:

```json
{
  "records": [
    {
      "record_id": "repair-123",
      "entity_type": "repair_job",
      "repair_cost": 9500,
      "job_duration_hours": 48,
      "repeated_repairs_30d": 5,
      "daily_job_count": 120
    }
  ]
}
```

The detector compares records in the submitted batch. A batch must contain one entity type. Production callers should submit representative cohorts (same entity type, region/service category, currency and relevant time window), not unrelated records. Small batches have limited statistical power.

Set `ANOMALY_API_TOKEN` to require a Bearer token on non-health endpoints. Keep this service on a private network and use service-to-service authentication at the gateway in production.

## Docker

```bash
docker compose up --build -d
curl http://localhost:8090/health
```

Compose starts the HTTP API, a RabbitMQ input consumer and RabbitMQ broker. The consumer listens on `fixforward.ml.anomaly.input`; producers publish a `DetectionRequest` JSON object to the default exchange using that queue as routing key. Anomaly output is published on routing key `ml.anomaly.detected.v1` on topic exchange `fixforward.events` as a versioned event envelope. The event contract is provisional and must be aligned with consuming services before production rollout. Invalid input is dead-lettered; transient failures receive three delayed retries.

Results are stored in SQLite for this standalone prototype. Production persistence ownership, retention and database technology must be agreed with the platform team before rollout.

## Sample data and CLI

```bash
python -m fixforward_ml.cli data/sample_repair_operations.csv
```

## Evaluation

The package exposes `evaluate_predictions` for labelled validation sets (precision, recall and F1). Run `python -m fixforward_ml.evaluation data/sample_repair_operations.csv` to generate a JSON report with a dataset SHA-256, precision, recall, F1, confusion matrix, false-positive/false-negative rates and affected record IDs across contamination values. The input must be a preselected labelled holdout cohort; labels are used only for metrics. The synthetic fixture is not a production benchmark. See [Model Card](docs/model-card.md) and [Production Readiness](docs/production-readiness.md).

Set `ANOMALY_AUTH_REQUIRED=true` and provide `ANOMALY_API_TOKEN` in shared deployments. If authentication is required but the token is missing, protected endpoints fail closed with HTTP 503.

## Tests

```bash
pip install -e ".[test]"
pytest --cov=fixforward_ml --cov-report=term-missing
```

CI runs unit/API/persistence/model-evaluation/consumer tests, a RabbitMQ publish integration test, a Docker image build, Compose validation, an HTTP API smoke test and a RabbitMQ consumer end-to-end smoke test.

## Integration contract still requiring agreement

The repository does not yet define an authoritative upstream producer or downstream result owner. The HTTP API and RabbitMQ schema are prototype boundaries; the exchange/routing key and event payload are provisional. See [Prototype Event Contract](docs/event-contract.md). Do not connect live customer data until data minimization, authorization, retention and event contracts are approved.
