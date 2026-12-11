def payload():
    rows = []
    for i in range(12):
        rows.append({
            "record_id": f"job-{i}", "entity_type": "repair_job",
            "repair_cost": 100 + i, "job_duration_hours": 2 + i / 10,
            "repeated_repairs_30d": 0, "daily_job_count": 20,
        })
    rows.append({
        "record_id": "outlier", "entity_type": "repair_job",
        "repair_cost": 9500, "job_duration_hours": 70,
        "repeated_repairs_30d": 12, "daily_job_count": 350,
    })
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
