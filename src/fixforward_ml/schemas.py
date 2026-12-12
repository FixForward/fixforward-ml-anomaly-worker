from datetime import datetime, timezone
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class AnomalyRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")
    record_id: str = Field(min_length=1, max_length=128)
    entity_type: Literal["repair_job", "provider", "operations"]
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    repair_cost: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    job_duration_hours: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    repeated_repairs_30d: int | None = Field(default=None, ge=0)
    daily_job_count: int | None = Field(default=None, ge=0)

    @field_validator("occurred_at")
    @classmethod
    def ensure_timezone(cls, value: datetime) -> datetime:
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value

    @model_validator(mode="after")
    def require_measurement(self):
        if all(getattr(self, name) is None for name in (
            "repair_cost", "job_duration_hours", "repeated_repairs_30d", "daily_job_count"
        )):
            raise ValueError("At least one anomaly feature must be supplied")
        return self


class DetectionRequest(BaseModel):
    records: list[AnomalyRecord] = Field(min_length=1, max_length=5000)
    contamination: float = Field(default=0.08, gt=0.0, le=0.25, allow_inf_nan=False)

    @model_validator(mode="after")
    def require_homogeneous_cohort(self):
        entity_types = {record.entity_type for record in self.records}
        if len(entity_types) > 1:
            raise ValueError("A detection batch must contain one entity_type cohort")
        return self


class AnomalyResult(BaseModel):
    anomaly_id: str = Field(default_factory=lambda: str(uuid4()))
    record_id: str
    entity_type: str
    occurred_at: datetime
    is_anomaly: bool
    anomaly_score: float = Field(ge=0, le=1)
    model: str
    reasons: list[str]
    feature_values: dict[str, float]


class DetectionResponse(BaseModel):
    results: list[AnomalyResult]
    records_processed: int
    anomalies_detected: int
    model_version: str = "0.1.0"
    disclaimer: str = "Anomaly signals require human investigation; they are not proof of fraud or misconduct."


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    service: str = "fixforward-ml-anomaly-worker"
