from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID


@dataclass(frozen=True)
class ClinicalObservation:
    patient_id: float
    duration: float | None
    event: float | None
    group: float | None


@dataclass(frozen=True)
class StoredAnalysis:
    id: UUID
    analysis: str
    status: str
    created_at: datetime
    request: dict[str, Any]
    counts: dict[str, int]
    warnings: list[str]
    schema_version: str
    artifact: dict[str, Any]
