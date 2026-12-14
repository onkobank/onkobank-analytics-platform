import json
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.analysis.domain import ClinicalObservation, StoredAnalysis
from app.analysis.schemas import AnalysisCreate


class ClinicalDataRepository:
    _TABLES = {"breast_clinical": "breast_clinical_clin"}
    _SURVIVAL = {"os": ("os_time", "os_event")}
    _VARIABLES = {"histology", "stage", "grade"}

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def load(self, request: AnalysisCreate) -> list[ClinicalObservation]:
        table = self._TABLES[request.dataset]
        duration_column, event_column = self._SURVIVAL[request.settings.survival]
        group_column = request.settings.grouping.variable
        clauses: list[str] = []
        parameters: dict[str, Any] = {}
        for index, item in enumerate(request.filters):
            if item.variable not in self._VARIABLES:
                raise ValueError("Unsupported filter variable")
            name = f"filter_{index}"
            clauses.append(f'"{item.variable}" = ANY(:{name})')
            parameters[name] = [float(value) for value in item.values]
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        query = text(
            f'SELECT patient_id, "{duration_column}" AS duration, '
            f'"{event_column}" AS event, "{group_column}" AS group_value '
            f'FROM "{table}"{where}'
        )
        result = await self._session.execute(query, parameters)
        return [
            ClinicalObservation(
                patient_id=float(row.patient_id),
                duration=float(row.duration) if row.duration is not None else None,
                event=float(row.event) if row.event is not None else None,
                group=float(row.group_value) if row.group_value is not None else None,
            )
            for row in result
        ]


class AnalysisResultRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def save(
            self,
            analysis_id: UUID,
            request: dict[str, Any],
            counts: dict[str, int],
            warnings: list[str],
            artifact: dict[str, Any],
    ) -> None:
        await self._session.execute(
            text("""
                 INSERT INTO analyses
                 (id, analysis_type, status, request, counts, warnings,
                  result_schema_version, artifact)
                 VALUES (:id, 'kaplan_meier', 'completed', CAST(:request AS jsonb),
                         CAST(:counts AS jsonb), CAST(:warnings AS jsonb),
                         :schema_version, CAST(:artifact AS jsonb))
                 """),
            {
                "id": analysis_id,
                "request": json.dumps(request),
                "counts": json.dumps(counts),
                "warnings": json.dumps(warnings),
                "schema_version": artifact["schema_version"],
                "artifact": json.dumps(artifact),
            },
        )
        for group in artifact["groups"]:
            await self._session.execute(
                text("""
                     INSERT INTO analysis_groups
                     (analysis_id, group_id, group_value, label, patient_count,
                      event_count, median_survival, median_reached)
                     VALUES (:analysis_id, :group_id, :group_value, :label, :patient_count,
                             :event_count, :median_survival, :median_reached)
                     """),
                {
                    "analysis_id": analysis_id,
                    "group_id": group["id"],
                    "group_value": str(group["value"]),
                    "label": group["label"],
                    "patient_count": group["patient_count"],
                    "event_count": group["event_count"],
                    "median_survival": group["median_survival"],
                    "median_reached": group["median_reached"],
                },
            )

    async def get(self, analysis_id: UUID) -> StoredAnalysis | None:
        result = await self._session.execute(
            text("""
                 SELECT id,
                        analysis_type,
                        status,
                        created_at,
                        request,
                        counts,
                        warnings,
                        result_schema_version,
                        artifact
                 FROM analyses
                 WHERE id = :id
                 """),
            {"id": analysis_id},
        )
        row = result.mappings().one_or_none()
        if row is None:
            return None
        return StoredAnalysis(
            id=row["id"],
            analysis=row["analysis_type"],
            status=row["status"],
            created_at=row["created_at"],
            request=row["request"],
            counts=row["counts"],
            warnings=row["warnings"],
            schema_version=row["result_schema_version"],
            artifact=row["artifact"],
        )
