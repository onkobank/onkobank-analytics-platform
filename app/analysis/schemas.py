from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


ClinicalVariable = Literal["histology", "stage", "grade"]
CohortVariable = Literal[
    "histology", "stage", "grade", "tumor_size", "node_positive", "stage_t", "stage_m",
    "age", "sex", "race", "diagnosis_year", "surgery", "chemotherapy", "esr_status",
    "her2_status", "pgr_status",
]


class ClinicalFilter(StrictModel):
    variable: ClinicalVariable
    values: list[int] = Field(min_length=1)

    @field_validator("values")
    @classmethod
    def validate_values(cls, values: list[int]) -> list[int]:
        if any(value not in {1, 2, 3, 4} for value in values):
            raise ValueError("values must contain only supported category codes 1, 2, 3, or 4")
        if len(values) != len(set(values)):
            raise ValueError("values must not contain duplicates")
        return values


class ClinicalGrouping(StrictModel):
    type: Literal["clinical"]
    variable: CohortVariable


class KaplanMeierSettings(StrictModel):
    survival: Literal["os"]
    follow_up_limit: float | None = Field(default=None, gt=0)
    grouping: ClinicalGrouping


class AnalysisCreate(StrictModel):
    analysis: Literal["kaplan_meier"]
    dataset: Literal["breast_clinical"]
    filters: list[ClinicalFilter] = Field(default_factory=list)
    settings: KaplanMeierSettings

    @model_validator(mode="after")
    def reject_duplicate_filters(self) -> "AnalysisCreate":
        variables = [item.variable for item in self.filters]
        if len(variables) != len(set(variables)):
            raise ValueError("each filter variable may appear only once")
        return self


class AnalysisLinks(BaseModel):
    self: str
    result: str
    display: str


class AnalysisCreated(BaseModel):
    id: UUID
    analysis: Literal["kaplan_meier"]
    status: Literal["completed"]
    links: AnalysisLinks


class AnalysisMetadata(BaseModel):
    id: UUID
    analysis: str
    status: str
    created_at: datetime
    request: dict
    counts: dict[str, int]
    warnings: list[str]
    links: AnalysisLinks


class AnalysisResult(BaseModel):
    id: UUID
    schema_version: str
    artifact: dict
