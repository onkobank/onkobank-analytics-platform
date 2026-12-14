from app.models import MatchType, ProbeSetOption
from app.repositories import ProbeRow
from app.services import ProbeNotFoundError, ProbeQualityService
import pytest


class FakeRepository:
    def __init__(self, rows: list[ProbeRow]) -> None:
        self.rows = rows

    async def find_exact(self, _: str) -> list[ProbeRow]:
        return self.rows


def row(probe_id: str, gene: str, *, score: float | None = 0.5, best: bool | None = False) -> ProbeRow:
    return ProbeRow(probe_id, gene, "gpl570", 2, 0.9, 0.8, True, score, best)


async def test_probe_id_precedence_and_deduplication() -> None:
    service = ProbeQualityService(FakeRepository([row("P1", "GENE1"), row("P1", "GENE2"), row("P2", "P1")]))
    result = await service.get_quality("p1", ProbeSetOption.ALL_VALUES)
    assert result.match_type is MatchType.PROBE_ID
    assert [probe.probe_id for probe in result.probes] == ["P1"]
    assert result.probes[0].gene_symbols == ["GENE1", "GENE2"]


async def test_jetset_filters_gene_matches_and_converts_legacy_values() -> None:
    legacy = ProbeRow("P1", "GENE", "gpl570", -1, -1, -1, -1, -1, -1)
    result = await ProbeQualityService(FakeRepository([row("P2", "GENE", best=False), legacy])).get_quality(
        "gene", ProbeSetOption.ALL_VALUES
    )
    legacy_result = next(probe for probe in result.probes if probe.probe_id == "P1")
    assert legacy_result.overall_score is None
    assert legacy_result.probe_count is None
    assert legacy_result.robust is None
    assert legacy_result.best_probe is None


async def test_unknown_term_raises_not_found() -> None:
    with pytest.raises(ProbeNotFoundError):
        await ProbeQualityService(FakeRepository([])).get_quality("UNKNOWN", ProbeSetOption.ALL_VALUES)
