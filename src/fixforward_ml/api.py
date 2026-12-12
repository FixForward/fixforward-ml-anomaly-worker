import hmac
import os
from functools import lru_cache

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from .detector import AnomalyDetector
from .messaging import RabbitMQPublisher
from .persistence import ResultStore
from .schemas import AnomalyResult, DetectionRequest, DetectionResponse, HealthResponse

@lru_cache
def get_store() -> ResultStore:
    return ResultStore(os.getenv("ANOMALY_DB_PATH", "data/anomalies.db"))

def get_detector() -> AnomalyDetector:
    return AnomalyDetector()

def get_publisher() -> RabbitMQPublisher:
    return RabbitMQPublisher()

def require_token(authorization: str | None = Header(default=None)) -> None:
    configured = os.getenv("ANOMALY_API_TOKEN")
    auth_required = os.getenv("ANOMALY_AUTH_REQUIRED", "false").strip().lower() in {"1", "true", "yes"}
    if auth_required and not configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Service authentication is required but ANOMALY_API_TOKEN is not configured",
        )
    if configured and not hmac.compare_digest(authorization or "", f"Bearer {configured}"):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid service token")

app = FastAPI(title="FixForward ML Anomaly Worker", version="0.1.0")


@app.exception_handler(RequestValidationError)
async def validation_error_response(request: Request, exc: RequestValidationError) -> JSONResponse:
    # Exclude raw input values from validation errors. Apart from avoiding
    # accidental data disclosure, this keeps NaN/Infinity input values from
    # breaking strict JSON response serialization.
    details = [
        {"loc": list(error.get("loc", ())), "msg": error.get("msg", "Invalid value"),
         "type": error.get("type", "value_error")}
        for error in exc.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": details})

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
    # Persist before publishing so a broker outage does not lose the analysis result.
    # Result IDs are deterministic; stores and downstream consumers must deduplicate event IDs.
    store.save_many(results)
    for result in results:
        if result.is_anomaly:
            try:
                publisher.publish(result)
            except Exception as exc:
                raise HTTPException(status_code=503, detail="Anomaly result persisted but event publishing failed; retry the request") from exc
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
