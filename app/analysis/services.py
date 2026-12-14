import asyncio
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.analysis.domain import StoredAnalysis
from app.analysis.repositories import AnalysisResultRepository, ClinicalDataRepository
from app.analysis.schemas import AnalysisCreate
from app.analysis.statistics import fit_kaplan_meier
from app.analysis.cohorts import classify_observations


class AnalysisNotFoundError(Exception):
    pass


class AnalysisService:
    def __init__(
            self,
            source_repository: ClinicalDataRepository,
            result_repository: AnalysisResultRepository,
            result_session: AsyncSession,
    ) -> None:
        self._source_repository = source_repository
        self._result_repository = result_repository
        self._result_session = result_session

    async def create(self, request: AnalysisCreate) -> UUID:
        observations = await self._source_repository.load(request)
        observations, labels = classify_observations(observations, request.settings.grouping.variable)
        artifact, counts, warnings = await asyncio.to_thread(
            fit_kaplan_meier, observations, request.settings.follow_up_limit
        )
        for group in artifact["groups"]:
            group["label"] = labels[int(group["value"])]
        analysis_id = uuid4()
        await self._result_repository.save(
            analysis_id,
            request.model_dump(mode="json"),
            counts,
            warnings,
            artifact,
        )
        await self._result_session.commit()
        return analysis_id


class AnalysisReader:
    def __init__(self, repository: AnalysisResultRepository) -> None:
        self._repository = repository

    async def get(self, analysis_id: UUID) -> StoredAnalysis:
        result = await self._repository.get(analysis_id)
        if result is None:
            raise AnalysisNotFoundError(str(analysis_id))
        return result
