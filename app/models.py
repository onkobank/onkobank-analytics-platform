from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class ProbeSetOption(StrEnum):
    USER_SELECTED = "user_selected"
    ALL_VALUES = "all_values"
    JETSET = "jetset"


class MatchType(StrEnum):
    PROBE_ID = "probe_id"
    GENE_SYMBOL = "gene_symbol"


class ProbeQuality(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    probe_id: str = Field(serialization_alias="probeId")
    gene_symbols: list[str] = Field(serialization_alias="geneSymbols")
    platform: str | None = None
    probe_count: int | None = Field(default=None, serialization_alias="probeCount")
    specificity: float | None = None
    coverage: float | None = None
    robust: bool | None = None
    overall_score: float | None = Field(default=None, serialization_alias="overallScore")
    best_probe: bool | None = Field(default=None, serialization_alias="bestProbe")


class ProbeQualityResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    query: str
    match_type: MatchType = Field(serialization_alias="matchType")
    probes: list[ProbeQuality]


class ErrorResponse(BaseModel):
    code: str
    message: str
    request_id: str = Field(serialization_alias="requestId")
