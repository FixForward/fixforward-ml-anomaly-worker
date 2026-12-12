def payload():
    rows = []
    for i in range(12):
        rows.append({"record_id": f"job-{i}", "entity_type": "repair_job",
            "repair_cost": 100 + i, "job_duration_hours": 2 + i / 10,
            "repeated_repairs_30d": 0, "daily_job_count": 20})
    rows.append({"record_id": "outlier", "entity_type": "repair_job",
        "repair_cost": 9500, "job_duration_hours": 70,
        "repeated_repairs_30d": 12, "daily_job_count": 350})
    return {"records": rows}


def test_health_is_public(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_detect_persists_and_lists_results(client):
    response = client.post("/v1/anomalies/detect", json=payload())
    assert response.status_code == 200
    body = response.json()
    assert body["records_processed"] == 13
    assert body["anomalies_detected"] >= 1
    anomaly_id = next(r["anomaly_id"] for r in body["results"] if r["record_id"] == "outlier")
    assert client.get(f"/v1/anomalies/{anomaly_id}").status_code == 200
    assert client.get("/v1/anomalies?anomalies_only=true").json()


def test_unknown_result_is_404(client):
    assert client.get("/v1/anomalies/not-real").status_code == 404


def test_invalid_negative_cost_is_rejected(client):
    body = {"records": [{"record_id": "bad", "entity_type": "repair_job", "repair_cost": -5}]}
    assert client.post("/v1/anomalies/detect", json=body).status_code == 422


def test_mixed_entity_cohort_is_rejected(client):
    body = {"records": [
        {"record_id": "a", "entity_type": "repair_job", "repair_cost": 10},
        {"record_id": "b", "entity_type": "provider", "daily_job_count": 2}
    ]}
    assert client.post("/v1/anomalies/detect", json=body).status_code == 422


def test_record_without_measurements_is_rejected(client):
    body = {"records": [{"record_id": "empty", "entity_type": "repair_job"}]}
    assert client.post("/v1/anomalies/detect", json=body).status_code == 422


def test_non_finite_measurement_is_rejected(client):
    # Send NaN as raw JSON so the request reaches FastAPI. httpx's json=
    # encoder correctly refuses to serialize non-finite Python floats.
    response = client.post(
        "/v1/anomalies/detect",
        content='{"records":[{"record_id":"nan","entity_type":"repair_job","repair_cost":NaN}]}',
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 422


def test_api_token_is_enforced_when_configured(client, monkeypatch):
    monkeypatch.setenv("ANOMALY_API_TOKEN", "test-secret")
    assert client.get("/v1/anomalies").status_code == 401
    assert client.get("/v1/anomalies", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert client.get("/v1/anomalies", headers={"Authorization": "Bearer test-secret"}).status_code == 200


def test_auth_required_fails_closed_when_secret_is_missing(client, monkeypatch):
    monkeypatch.delenv("ANOMALY_API_TOKEN", raising=False)
    monkeypatch.setenv("ANOMALY_AUTH_REQUIRED", "true")
    response = client.get("/v1/anomalies")
    assert response.status_code == 503
    assert "not configured" in response.json()["detail"]
