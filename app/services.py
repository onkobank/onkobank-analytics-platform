from collections import defaultdict

from app.models import MatchType, ProbeQuality, ProbeQualityResponse, ProbeSetOption
from app.repositories import ProbeQualityRepository, ProbeRow


class ProbeNotFoundError(Exception):
    pass


def _null_legacy(value: float | int | None) -> float | int | None:
    return None if value == -1 else value


def _null_legacy_bool(value: bool | int | None) -> bool | None:
    if value is None or value == -1:
        return None
    return bool(value)


class ProbeQualityService:
    def __init__(self, repository: ProbeQualityRepository) -> None:
        self._repository = repository

    async def get_quality(
            self, term: str, probe_set_option: ProbeSetOption
    ) -> ProbeQualityResponse:
        rows = await self._repository.find_exact(term)
        probe_rows = [row for row in rows if row.probe_id.casefold() == term.casefold()]
        match_type = MatchType.PROBE_ID if probe_rows else MatchType.GENE_SYMBOL
        selected = probe_rows if probe_rows else rows

        if probe_set_option is ProbeSetOption.JETSET and match_type is MatchType.GENE_SYMBOL:
            selected = [row for row in selected if row.best_probe is True]
        if not selected:
            raise ProbeNotFoundError(term)

        grouped: dict[str, list[ProbeRow]] = defaultdict(list)
        for row in selected:
            grouped[row.probe_id].append(row)

        probes = [self._to_probe_quality(probe_id, group) for probe_id, group in grouped.items()]
        probes.sort(
            key=lambda probe: (
                probe.best_probe is not True,
                -(probe.overall_score if probe.overall_score is not None else float("-inf")),
                probe.probe_id,
            )
        )
        return ProbeQualityResponse(query=term, match_type=match_type, probes=probes)

    @staticmethod
    def _to_probe_quality(probe_id: str, rows: list[ProbeRow]) -> ProbeQuality:
        first = rows[0]
        genes = sorted({row.gene_symbol for row in rows if row.gene_symbol})
        return ProbeQuality(
            probe_id=probe_id,
            gene_symbols=genes,
            platform=first.platform,
            probe_count=_null_legacy(first.probe_count),
            specificity=_null_legacy(first.specificity),
            coverage=_null_legacy(first.coverage),
            robust=_null_legacy_bool(first.robust),
            overall_score=_null_legacy(first.overall_score),
            best_probe=_null_legacy_bool(first.best_probe),
        )
