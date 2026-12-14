from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


@dataclass(frozen=True)
class ProbeRow:
    probe_id: str
    gene_symbol: str
    platform: str | None
    probe_count: int | None
    specificity: float | None
    coverage: float | None
    robust: bool | None
    overall_score: float | None
    best_probe: bool | None


class ProbeQualityRepository:
    """Read-only adapter for the legacy KMplot PostgreSQL schema.

    The deployed schema exposes `genevsaffy` mappings and optional `jetset_score2`
    quality values. All user input is supplied as a bound parameter.
    """

    _QUERY = text("""
                  SELECT g.affyid     AS probe_id,
                         g.genesymbol AS gene_symbol,
                         g.platform,
                         j.nprobes    AS probe_count,
                         j.specificity,
                         j.coverage,
                         j.robust,
                         j.overall    AS overall_score,
                         j.best       AS best_probe
                  FROM genevsaffy AS g
                           LEFT JOIN jetset_score2 AS j ON j.affyid = g.affyid
                  WHERE lower(g.affyid) = lower(:term)
                     OR lower(g.genesymbol) = lower(:term)
                  """)

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def find_exact(self, term: str) -> list[ProbeRow]:
        result = await self._session.execute(self._QUERY, {"term": term})
        return [ProbeRow(**dict(row)) for row in result.mappings()]
