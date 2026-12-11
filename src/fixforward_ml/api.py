import os
from functools import lru_cache

from fastapi import Depends, FastAPI, Header, HTTPException, Query, status

from .detector import AnomalyDetector
from .messaging import RabbitMQPublisher
from .persistence import ResultStore
from .schemas import AnomalyResult, DetectionRequest, DetectionResponse, HealthResponse

API_TOKEN = os.getenv("ANOMALY_API_TOKEN")


@lru_cache
def get_store() -> ResultStore:
    return ResultStore(os.getenv("ANOMALY_DB_PATH", "data/anomalies.db"))


def get_detector() -> AnomalyDetector:
    return AnomalyDetector()


def get_publisher() -> RabbitMQPublisher:
    return RabbitMQPublisher()


def require_token(authorization: str | None = Header(default=None)) -> None:
    if API_TOKEN:
        expected = f"Bearer {API_TOKEN}"
        if authorization != expected:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid service token")


app = FastAPI(title="FixForward ML Anomaly Worker", version="0.1.0")


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse()


@app.post("/v1/anomalies/detect", response_model=DetectionResponse, dependencies=[Depends(require_token)])
def detect(
    request: DetectionRequest,
    detector: AnomalyDetector = Depends(get_detector),
    store: ResultStore = Depends(get_store),
    publisher: RabbitMQPublisher = Depends(get_publisher),
) -> DetectionResponse:
    results = detector.detect(request.records, request.contamination)
    store.save_many(results)
    for result in results:
        if result.is_anomaly:
            try:
                publisher.publish(result)
            except Exception as exc:
                # Persisted results remain queryable; surface publish failure for retry by caller.
                raise HTTPException(status_code=503, detail=f"Anomaly event publishing failed: {exc}") from exc
    return DetectionResponse(
        results=results,
        records_processed=len(results),
        anomalies_detected=sum(result.is_anomaly for result in results),
    )


@app.get("/v1/anomalies", response_model=list[AnomalyResult], dependencies=[Depends(require_token)])
def list_anomalies(
    limit: int = Query(default=100, ge=1, le=1000),
    anomalies_only: bool = False,
    store: ResultStore = Depends(get_store),
) -> list[AnomalyResult]:
    return store.list_recent(limit, anomalies_only)


@app.get("/v1/anomalies/{anomaly_id}", response_model=AnomalyResult, dependencies=[Depends(require_token)])
def get_anomaly(anomaly_id: str, store: ResultStore = Depends(get_store)) -> AnomalyResult:
    result = store.get(anomaly_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Anomaly result not found")
    return result
