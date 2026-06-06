from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def to_timestamp(value: datetime | None = None) -> str:
    timestamp = value or utc_now()
    return timestamp.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def parse_timestamp(value: str) -> datetime:
    if value.endswith("Z"):
        value = value[:-1] + "+00:00"
    return datetime.fromisoformat(value).astimezone(timezone.utc)


def generate_id(prefix: str) -> str:
    return f"{prefix}-{uuid4().hex[:12]}"


@dataclass(slots=True)
class Service:
    service_id: str
    display_name: str
    team: str
    tier: str
    availability_target: float
    latency_target: float
    latency_threshold_ms: int
    description: str
    created_at: str = field(default_factory=to_timestamp)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class Deployment:
    deployment_id: str
    service_id: str
    version: str
    change_ref: str
    actor: str
    started_at: str = field(default_factory=to_timestamp)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class MetricSample:
    sample_id: str
    service_id: str
    recorded_at: str
    window_minutes: int
    requests: int
    errors: int
    latency_p95_ms: float
    saturation: float
    traffic_rps: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class ObjectiveWindowResult:
    window_minutes: int
    sli: float
    burn_rate: float
    status: str
    sample_count: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class ObjectiveReport:
    objective: str
    target: float
    current_sli: float
    error_budget_remaining: float
    windows: list[ObjectiveWindowResult]

    def to_dict(self) -> dict[str, Any]:
        return {
            "objective": self.objective,
            "target": self.target,
            "current_sli": self.current_sli,
            "error_budget_remaining": self.error_budget_remaining,
            "windows": [window.to_dict() for window in self.windows],
        }


@dataclass(slots=True)
class ServiceReport:
    service: Service
    evaluated_at: str
    status: str
    severity: str
    objectives: list[ObjectiveReport]
    latest_sample_at: str | None
    traffic_rps: float
    saturation: float
    recent_deployment_version: str | None
    recent_deployment_started_at: str | None
    suspected_cause: str
    symptoms: list[str]
    recommended_actions: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "service": self.service.to_dict(),
            "evaluated_at": self.evaluated_at,
            "status": self.status,
            "severity": self.severity,
            "objectives": [objective.to_dict() for objective in self.objectives],
            "latest_sample_at": self.latest_sample_at,
            "traffic_rps": self.traffic_rps,
            "saturation": self.saturation,
            "recent_deployment_version": self.recent_deployment_version,
            "recent_deployment_started_at": self.recent_deployment_started_at,
            "suspected_cause": self.suspected_cause,
            "symptoms": list(self.symptoms),
            "recommended_actions": list(self.recommended_actions),
        }


@dataclass(slots=True)
class Incident:
    incident_id: str
    service_id: str
    service_name: str
    severity: str
    status: str
    summary: str
    suspected_cause: str
    opened_at: str
    updated_at: str
    objectives: list[str]
    recommended_actions: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "incident_id": self.incident_id,
            "service_id": self.service_id,
            "service_name": self.service_name,
            "severity": self.severity,
            "status": self.status,
            "summary": self.summary,
            "suspected_cause": self.suspected_cause,
            "opened_at": self.opened_at,
            "updated_at": self.updated_at,
            "objectives": list(self.objectives),
            "recommended_actions": list(self.recommended_actions),
        }

